#!/usr/bin/env python3
"""
Phase 4: Visual era estimation for undated photos.

Uses image analysis features already stored in catalog.db (is_grayscale,
format_type, avg_saturation, color_pixels_pct) to assign rough decade
estimates to photos currently marked date_confidence='unknown'.

Two types of fix applied:

1. Folder-decade override: photos in folders named '2000s', '2010s' etc. that
   the original regex missed — assigned date_confidence='decade' (high trust).

2. Visual estimate: photos with no folder decade signal, estimated from color
   saturation, grayscale, and format type — assigned date_confidence='visual_estimate'.
   For Scanned/ photos a neighbour-smoothing pass refines estimates using scan
   sequence order (consecutive scans from the same album tend to share an era).

Non-destructive: only updates rows where date_confidence='unknown'.

Usage:
    python3 cluster_scanned.py            # update catalog
    python3 cluster_scanned.py --dry-run  # preview only, no changes written
    python3 cluster_scanned.py --report   # summary statistics only
"""

import re
import sqlite3
import sys
from pathlib import Path

DB_PATH = Path("/home/fsargent/media/external-ssd/Sargent Family Archive/catalog.db")

# Calibration from known-dated photos (see queries.sql):
#   1950s color: avg_sat=0.148, color_pct=0.423
#   1960s color: avg_sat=0.181, color_pct=0.437
#   1970s color: avg_sat=0.323, color_pct=0.722
#   1980s color: avg_sat=0.317, color_pct=0.717
#   1990s color: avg_sat=0.278, color_pct=0.639

SMOOTHING_WINDOW    = 5     # ±N neighbours in scan-sequence order
SMOOTHING_THRESHOLD = 0.60  # fraction of window that must agree to smooth

# Matches any decade folder the original DECADE_RE missed (2000s, 2010s, etc.)
FOLDER_DECADE_RE = re.compile(r'\b((?:1[89]|20)\d0)s\b')


# ── Visual era heuristic ───────────────────────────────────────────────────────

def visual_era_estimate(is_grayscale, format_type, avg_saturation, color_pixels_pct):
    """Return (year_min, year_max, year_est, rationale) from visual features."""
    sat  = avg_saturation    or 0.0
    cpct = color_pixels_pct or 0.0
    fmt  = format_type       or "unknown"

    if is_grayscale:
        if fmt == "square":
            return 1963, 1975, 1968, "bw_square_instamatic"
        if fmt == "tall_portrait":
            return 1910, 1950, 1932, "bw_tall_portrait"
        if fmt in ("landscape_35mm", "moderate_landscape"):
            return 1930, 1965, 1950, "bw_landscape"
        return 1920, 1965, 1945, "bw_unknown_format"

    # Color photo — calibrated against known-dated photos
    if sat < 0.17 and cpct < 0.50:
        return 1950, 1970, 1960, "color_faded"           # early faded color
    if sat > 0.28 and cpct > 0.62:
        if fmt == "square":
            return 1965, 1982, 1974, "color_rich_square"  # Instamatic color
        return 1975, 1995, 1982, "color_rich"
    if sat > 0.20 and cpct > 0.50:
        return 1965, 1985, 1975, "color_mid"
    return 1960, 1985, 1972, "color_ambiguous"


def decade_of(year_est):
    return (year_est // 10) * 10


# ── Neighbour smoothing ────────────────────────────────────────────────────────

def smooth_sequence(rows):
    """
    Slide a window over scan-sequence-sorted rows, applying majority-decade
    voting.  Returns {photo_id: (yr_min, yr_max, yr_est, rationale)} for rows
    whose decade estimate changed.
    """
    n        = len(rows)
    est_list = [r["year_est"] for r in rows]
    overrides = {}

    for i, row in enumerate(rows):
        lo     = max(0, i - SMOOTHING_WINDOW)
        hi     = min(n - 1, i + SMOOTHING_WINDOW)
        window = est_list[lo : hi + 1]

        votes = {}
        for y in window:
            d = decade_of(y)
            votes[d] = votes.get(d, 0) + 1

        dominant_decade, dominant_count = max(votes.items(), key=lambda kv: kv[1])
        fraction = dominant_count / len(window)

        if fraction >= SMOOTHING_THRESHOLD and decade_of(row["year_est"]) != dominant_decade:
            overrides[row["id"]] = (
                dominant_decade,
                dominant_decade + 9,
                dominant_decade + 5,
                "smoothed_" + row["rationale"],
            )
            est_list[i] = dominant_decade + 5

    return overrides


# ── Main ──────────────────────────────────────────────────────────────────────

def run(dry_run=False, report_only=False):
    if not DB_PATH.exists():
        print(f"ERROR: catalog not found at {DB_PATH}")
        print("Is the external SSD mounted?")
        sys.exit(1)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    # Ensure visual_rationale column exists (harmless if already present)
    try:
        conn.execute("ALTER TABLE photos ADD COLUMN visual_rationale TEXT")
        conn.commit()
    except Exception:
        pass

    unknowns = conn.execute("""
        SELECT id, path, rel_path, scan_sequence, folder_decade,
               is_grayscale, format_type, avg_saturation, color_pixels_pct
        FROM photos
        WHERE date_confidence = 'unknown'
          AND filename NOT LIKE '._%'
          AND is_back = 0
    """).fetchall()

    print(f"Unknown front-photos to process: {len(unknowns):,}")

    folder_decade_fixes = {}   # id → (yr_min, yr_max, yr_est, confidence, rationale)
    visual_estimates    = {}   # id → (yr_min, yr_max, yr_est, rationale)

    for row in unknowns:
        # Fix 1: folder decade that the original regex missed (e.g. '2000s', '2010s').
        # Check every folder component in rel_path (excluding the filename).
        # A component matches if it IS exactly a decade string like "2000s", not
        # just a substring (so "2000s_Photos" also counts but "1987_July" does not
        # — FOLDER_DECADE_RE uses word boundaries).
        found_decade = None
        for part in Path(row["rel_path"]).parts[:-1]:
            m = FOLDER_DECADE_RE.match(part)   # full-component match
            if m:
                found_decade = int(m.group(1))
                break
        if found_decade is not None:
            d = found_decade
            folder_decade_fixes[row["id"]] = (d, d + 9, d + 5, "decade", "folder_decade_fix")
            continue   # don't also visual-estimate these

        # Fix 2: visual era estimate
        yr_min, yr_max, yr_est, rationale = visual_era_estimate(
            row["is_grayscale"],
            row["format_type"],
            row["avg_saturation"],
            row["color_pixels_pct"],
        )
        visual_estimates[row["id"]] = (yr_min, yr_max, yr_est, rationale)

    # Neighbour smoothing for Scanned/ sequential photos
    scanned_rows = [
        dict(row) | {"year_est": visual_estimates[row["id"]][2],
                     "rationale": visual_estimates[row["id"]][3]}
        for row in unknowns
        if row["id"] in visual_estimates
           and row["rel_path"].startswith("Scanned/")
           and row["scan_sequence"] is not None
    ]
    scanned_rows.sort(key=lambda r: r["scan_sequence"])
    overrides = smooth_sequence(scanned_rows)
    visual_estimates.update(overrides)
    smoothed_count = len(overrides)

    # ── Stats ─────────────────────────────────────────────────────────────────
    print(f"\nFolder-decade fixes (correct decade, already known from folder name):")
    decade_fd = {}
    for _, (yr_min, yr_max, yr_est, conf, rat) in folder_decade_fixes.items():
        d = f"{decade_of(yr_est)}s"
        decade_fd[d] = decade_fd.get(d, 0) + 1
    for d in sorted(decade_fd):
        print(f"  {d}: {decade_fd[d]:>5,} photos  (→ date_confidence='decade')")

    print(f"\nVisual era estimates:")
    decade_ve = {}
    rationale_counts = {}
    for _, (yr_min, yr_max, yr_est, rationale) in visual_estimates.items():
        d = f"{decade_of(yr_est)}s"
        decade_ve[d] = decade_ve.get(d, 0) + 1
        rationale_counts[rationale] = rationale_counts.get(rationale, 0) + 1
    for d in sorted(decade_ve):
        print(f"  {d}: {decade_ve[d]:>5,} photos  (→ date_confidence='visual_estimate')")

    print(f"\n  Rationale breakdown:")
    for rat, cnt in sorted(rationale_counts.items(), key=lambda kv: -kv[1]):
        print(f"    {rat:<38} {cnt:>5,}")

    print(f"\n  Neighbour-smoothing adjusted: {smoothed_count:,} photos")

    total_fixed = len(folder_decade_fixes) + len(visual_estimates)
    print(f"\nTotal to update: {total_fixed:,} photos")

    if report_only:
        conn.close()
        return

    if dry_run:
        print("\n-- DRY RUN — no database changes --")
        conn.close()
        return

    # ── Write ─────────────────────────────────────────────────────────────────
    print(f"\nWriting to catalog...")

    for photo_id, (yr_min, yr_max, yr_est, confidence, rationale) in folder_decade_fixes.items():
        conn.execute("""
            UPDATE photos
            SET year_min = ?, year_max = ?, year_est = ?,
                date_confidence = 'decade',
                visual_rationale = ?
            WHERE id = ? AND date_confidence = 'unknown'
        """, (yr_min, yr_max, yr_est, rationale, photo_id))

    for photo_id, (yr_min, yr_max, yr_est, rationale) in visual_estimates.items():
        conn.execute("""
            UPDATE photos
            SET year_min = ?, year_max = ?, year_est = ?,
                date_confidence = 'visual_estimate',
                visual_rationale = ?
            WHERE id = ? AND date_confidence = 'unknown'
        """, (yr_min, yr_max, yr_est, rationale, photo_id))

    conn.commit()

    print("\nConfidence tier breakdown after update:")
    for row in conn.execute("""
        SELECT date_confidence, COUNT(*) as n
        FROM photos WHERE filename NOT LIKE '._%'
        GROUP BY date_confidence ORDER BY n DESC
    """):
        print(f"  {row[0]:<22} {row[1]:>6,}")

    conn.close()
    print(f"\nDone. {total_fixed:,} photos updated.")


if __name__ == "__main__":
    dry_run     = "--dry-run" in sys.argv
    report_only = "--report"  in sys.argv
    run(dry_run=dry_run, report_only=report_only)
