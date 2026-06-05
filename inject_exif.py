#!/usr/bin/env python3
"""
Phase 2: EXIF Date Injection
Reads year_est + date_confidence from catalog.db, writes DateTimeOriginal
and CreateDate into each photo using exiftool's CSV import mode (one subprocess
call for the whole batch — much faster than per-file calls).

Skips:
  - macOS sidecar files (._* prefix)
  - Photo backs (is_back = 1)
  - date_confidence = 'unknown'
  - Photos that already have a non-scanner EXIF date

Usage:
  python3 inject_exif.py            # inject dates
  python3 inject_exif.py --dry-run  # preview only, no changes written
"""

import csv
import json
import subprocess
import sys
import tempfile
from pathlib import Path

DB_PATH = Path("/home/fsargent/media/external-ssd/Sargent Family Archive/catalog.db")
ARCHIVE_ROOT = Path("/home/fsargent/media/external-ssd/Sargent Family Archive/Master Photo Library")

# Scanner session was September 2019 — any date starting with "2019" is treated as absent.
# Genuine family photos from 2019 are unlikely in this archive.
SCANNER_YEAR_PREFIX = "2019"


def check_prereqs():
    r = subprocess.run(["exiftool", "-ver"], capture_output=True)
    if r.returncode != 0:
        print("ERROR: exiftool not found.")
        print("Install with:  sudo apt install libimage-exiftool-perl")
        sys.exit(1)

    if not DB_PATH.exists():
        print(f"ERROR: catalog not found at {DB_PATH}")
        print("Is the external SSD mounted?")
        sys.exit(1)

    if not ARCHIVE_ROOT.exists():
        print(f"ERROR: archive not found at {ARCHIVE_ROOT}")
        print("Is the external SSD mounted?")
        sys.exit(1)


def read_existing_exif():
    """Batch-read DateTimeOriginal for all files in the archive. Returns {abs_path: date_str}."""
    print("Reading existing EXIF dates from archive (may take a few minutes)...")
    result = subprocess.run(
        ["exiftool", "-json", "-DateTimeOriginal", "-r", str(ARCHIVE_ROOT)],
        capture_output=True, text=True
    )
    # exiftool exits 1 when some files have no tag — that's normal
    if result.returncode > 1:
        print(f"ERROR reading EXIF: {result.stderr[:500]}", file=sys.stderr)
        sys.exit(1)

    existing = {}
    try:
        for rec in json.loads(result.stdout or "[]"):
            path = rec.get("SourceFile")
            date = rec.get("DateTimeOriginal")
            if path:
                existing[str(Path(path).resolve())] = date
    except json.JSONDecodeError as e:
        print(f"WARNING: could not parse exiftool JSON output: {e}", file=sys.stderr)
    return existing


def load_catalog():
    """Return rows from catalog that are candidates for EXIF injection."""
    import sqlite3
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("""
        SELECT path, filename, year_est, date_confidence
        FROM photos
        WHERE filename NOT LIKE '._%'
          AND is_back = 0
          AND date_confidence != 'unknown'
          AND year_est IS NOT NULL
        ORDER BY year_est
    """).fetchall()
    conn.close()
    return rows


def exif_date(year_est: int) -> str:
    return f"{year_est}:01:01 00:00:00"


def inject_exif(dry_run: bool):
    check_prereqs()

    existing_exif = read_existing_exif()
    rows = load_catalog()

    to_inject = []
    skipped_good = 0
    skipped_missing = 0

    for row in rows:
        path = str(Path(row["path"]).resolve())

        if not Path(path).exists():
            skipped_missing += 1
            continue

        current = existing_exif.get(path)
        if current and not current.startswith(SCANNER_YEAR_PREFIX):
            skipped_good += 1
            continue

        to_inject.append((path, exif_date(row["year_est"]), row["date_confidence"]))

    print(f"\nCatalog candidates:       {len(rows):>6,}")
    print(f"Will inject:              {len(to_inject):>6,}")
    print(f"Skipped (good EXIF):      {skipped_good:>6,}")
    print(f"Skipped (file not found): {skipped_missing:>6,}")

    if not to_inject:
        print("\nNothing to inject.")
        return

    if dry_run:
        print("\n-- DRY RUN — no files will be modified --")
        by_year = {}
        for _, date_str, confidence in to_inject:
            year = date_str[:4]
            by_year[year] = by_year.get(year, 0) + 1
        for year, count in sorted(by_year.items()):
            print(f"  {year}: {count} photos")
        return

    # Write CSV for exiftool batch import
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".csv", delete=False, newline=""
    ) as f:
        csv_path = f.name
        writer = csv.writer(f)
        writer.writerow(["SourceFile", "DateTimeOriginal", "CreateDate"])
        for path, date_str, _ in to_inject:
            writer.writerow([path, date_str, date_str])

    print(f"\nInjecting via exiftool CSV import ({len(to_inject):,} files)...")
    try:
        result = subprocess.run(
            ["exiftool", f"-csv={csv_path}", "-overwrite_original", "-progress"],
            capture_output=False,  # let progress stream to terminal
        )
        if result.returncode > 1:
            print(f"\nERROR: exiftool exited {result.returncode}")
            sys.exit(1)
    finally:
        Path(csv_path).unlink(missing_ok=True)

    print("\nDone.")
    print(f"  {len(to_inject):,} photos updated with DateTimeOriginal + CreateDate")
    print(f"  {skipped_good:,} photos left untouched (already correctly dated)")


if __name__ == "__main__":
    dry_run = "--dry-run" in sys.argv
    inject_exif(dry_run)
