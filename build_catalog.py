#!/usr/bin/env python3
"""
Sargent Family Archive — Phase 1 Catalog Builder
Walks all photos, extracts image analysis and date signals, stores in SQLite.
"""

import os
import re
import sqlite3
import sys
from pathlib import Path

try:
    from PIL import Image
except ImportError:
    print("ERROR: pip install Pillow")
    sys.exit(1)

ARCHIVE_ROOT = Path("/home/fsargent/media/external-ssd/Sargent Family Archive/Master Photo Library")
DB_PATH = Path("/home/fsargent/media/external-ssd/Sargent Family Archive/catalog.db")
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".gif", ".bmp"}

FAMILY = [
    ("Stefan Sargent", "Dad",   "1936-12-27"),
    ("Tricia Rose",    "Mum",   "1947-09-02"),
    ("Will Sargent",   "Will",  "1974-11-20"),
    ("Claudia Lang",   "Cissy", "1976-09-21"),
    ("Felix Sargent",  "Felix", "1985-12-26"),
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS family_members (
    id        INTEGER PRIMARY KEY,
    name      TEXT NOT NULL,
    nickname  TEXT,
    birth_date DATE NOT NULL
);

CREATE TABLE IF NOT EXISTS photos (
    id                 INTEGER PRIMARY KEY,
    path               TEXT NOT NULL UNIQUE,
    filename           TEXT NOT NULL,
    rel_path           TEXT NOT NULL,      -- relative to ARCHIVE_ROOT

    -- File info
    file_size_kb       REAL,

    -- Image dimensions
    width              INTEGER,
    height             INTEGER,
    aspect_ratio       REAL,
    format_type        TEXT,               -- square|landscape_35mm|portrait|panoramic|tall_portrait|unknown

    -- Color analysis
    is_grayscale       INTEGER,            -- 1=B&W, 0=color (boolean)
    avg_saturation     REAL,
    color_pixels_pct   REAL,              -- % pixels with saturation > 0.15

    -- Date signals from folder hierarchy
    folder_top         TEXT,              -- first meaningful folder (e.g., '1970s')
    folder_decade      TEXT,              -- e.g., '1970s'
    folder_decade_int  INTEGER,           -- e.g., 1970
    folder_year        INTEGER,           -- e.g., 1974 (if in year subfolder)
    folder_year_label  TEXT,              -- e.g., '1974 - William Born'

    -- Date signals from filename
    filename_year      INTEGER,
    filename_decade    TEXT,
    filename_month     INTEGER,
    is_scan_date       INTEGER,           -- 1 if date in filename is a scanner date (2019)
    subject_label      TEXT,              -- e.g., 'Claudia Baby', 'Black and White'
    is_back            INTEGER,           -- 1 if _b suffix (back of photo, may have handwriting)
    is_front           INTEGER,           -- 1 if _a suffix (front)
    scan_sequence      INTEGER,           -- numeric scan ID if sequential scan filename

    -- Synthesised date estimate
    year_min           INTEGER,
    year_max           INTEGER,
    year_est           INTEGER,           -- best single year estimate
    date_confidence    TEXT,             -- exact|year|year_approx|decade|unknown

    -- Notes / manual overrides
    notes              TEXT,
    catalogued_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_photos_year       ON photos(year_est);
CREATE INDEX IF NOT EXISTS idx_photos_decade     ON photos(folder_decade);
CREATE INDEX IF NOT EXISTS idx_photos_confidence ON photos(date_confidence);
CREATE INDEX IF NOT EXISTS idx_photos_is_back    ON photos(is_back);
CREATE INDEX IF NOT EXISTS idx_photos_grayscale  ON photos(is_grayscale);
CREATE INDEX IF NOT EXISTS idx_photos_format     ON photos(format_type);
"""


def init_db(conn):
    conn.executescript(SCHEMA)
    conn.execute("DELETE FROM family_members")
    conn.executemany(
        "INSERT INTO family_members(name, nickname, birth_date) VALUES (?,?,?)",
        FAMILY,
    )
    conn.commit()


# ── Image analysis ────────────────────────────────────────────────────────────

def classify_aspect(w, h):
    if w == 0 or h == 0:
        return "unknown"
    r = w / h
    if r < 0.70:
        return "tall_portrait"
    if r < 1.15:
        return "square"           # Instamatic era (1963–1982)
    if r < 1.35:
        return "moderate_landscape"
    if r < 1.65:
        return "landscape_35mm"   # standard 35mm
    return "panoramic"


def analyze_image(path):
    """Return (width, height, aspect_ratio, format_type, is_grayscale, avg_sat, color_pct)."""
    try:
        with Image.open(path) as img:
            w, h = img.size
            thumb = img.convert("RGB").resize((80, 80), Image.LANCZOS)
            pixels = list(thumb.convert("RGB").getdata())
            sats = []
            for r, g, b in pixels:
                mx = max(r, g, b)
                mn = min(r, g, b)
                sats.append((mx - mn) / max(mx, 1))
            avg_sat = sum(sats) / len(sats)
            color_pct = sum(1 for s in sats if s > 0.15) / len(sats)
            is_gray = int(color_pct < 0.08)
            return w, h, round(w / h, 3), classify_aspect(w, h), is_gray, round(avg_sat, 4), round(color_pct, 4)
    except Exception:
        return None, None, None, "unknown", None, None, None


# ── Date parsing ──────────────────────────────────────────────────────────────

DECADE_RE    = re.compile(r'\b((?:1[89]|20)\d0)s\b')
YEAR_RE      = re.compile(r'\b(1[89]\d\d|20[012]\d)\b')
SCAN_DATE_RE = re.compile(r'^20190[89]\d{2}_')   # scanner session Sept 2019
MONTH_RE     = re.compile(r'[_\-](January|February|March|April|May|June|July|August|September|October|November|December)[_\-]', re.I)
MONTHS = {"january":1,"february":2,"march":3,"april":4,"may":5,"june":6,
          "july":7,"august":8,"september":9,"october":10,"november":11,"december":12}
BACK_RE  = re.compile(r'_b$', re.I)
FRONT_RE = re.compile(r'_a$', re.I)
SEQ_RE   = re.compile(r'^(\d{4,7})[_\.]')


def parse_folder_signals(rel_path: str):
    """Extract decade, year, and label from the folder path components."""
    parts = Path(rel_path).parts  # e.g., ('1970s', '1974 - William Born', 'img.jpg')
    folder_top = parts[0] if parts else None
    folder_decade = None
    folder_decade_int = None
    folder_year = None
    folder_year_label = None

    for part in parts[:-1]:  # skip filename
        m = DECADE_RE.search(part)
        if m and folder_decade is None:
            folder_decade = m.group(0)
            folder_decade_int = int(m.group(1))
        # Year subfolder: starts with 4-digit year
        y = re.match(r'^(1[89]\d\d|20[012]\d)\b', part)
        if y:
            folder_year = int(y.group(1))
            folder_year_label = part.strip()

    return folder_top, folder_decade, folder_decade_int, folder_year, folder_year_label


def parse_filename_signals(filename: str):
    stem = Path(filename).stem

    is_back  = int(bool(BACK_RE.search(stem)))
    is_front = int(bool(FRONT_RE.search(stem)))
    is_scan_date = int(bool(SCAN_DATE_RE.match(filename)))

    decade_m = DECADE_RE.search(stem)
    filename_decade = decade_m.group(0) if decade_m else None

    years = [int(y) for y in YEAR_RE.findall(stem) if not SCAN_DATE_RE.match(filename)]
    # Exclude years that look like scan sequence numbers (not realistic photo years)
    years = [y for y in years if 1800 <= y <= 2020]
    filename_year = years[0] if years else None

    month_m = MONTH_RE.search(stem)
    filename_month = MONTHS[month_m.group(1).lower()] if month_m else None

    # Sequential scan ID
    seq_m = SEQ_RE.match(filename)
    scan_sequence = int(seq_m.group(1)) if seq_m and not filename_year else None

    # Subject label: descriptive text stripped of numbers and year tokens
    label = re.sub(r'[_\-]', ' ', stem)
    label = re.sub(r'\b\d+\b', '', label)
    label = re.sub(r'\b(19|20)\d{2}s?\b', '', label)
    label = re.sub(r'\b[ab]\b', '', label, flags=re.I)
    label = re.sub(r'\s+', ' ', label).strip()
    subject_label = label if label else None

    return (filename_decade, filename_year, filename_month,
            is_scan_date, is_back, is_front, scan_sequence, subject_label)


def synthesize_date(folder_decade_int, folder_year, filename_year,
                    filename_decade, is_scan_date):
    """Return (year_min, year_max, year_est, confidence)."""
    if folder_year:
        return folder_year, folder_year, folder_year, "year"
    if filename_year and not is_scan_date:
        return filename_year, filename_year, filename_year, "year_approx"
    if folder_decade_int:
        return folder_decade_int, folder_decade_int + 9, folder_decade_int + 5, "decade"
    if filename_decade:
        d = int(filename_decade[:-1])
        return d, d + 9, d + 5, "decade"
    return None, None, None, "unknown"


# ── Main walk ─────────────────────────────────────────────────────────────────

def walk_photos(root: Path):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith('.'))
        for fname in sorted(filenames):
            if Path(fname).suffix.lower() in IMAGE_EXTENSIONS:
                yield Path(dirpath) / fname


def build_catalog():
    print(f"Database: {DB_PATH}")
    print(f"Archive:  {ARCHIVE_ROOT}")

    conn = sqlite3.connect(DB_PATH)
    init_db(conn)

    processed = 0
    errors = 0

    for photo_path in walk_photos(ARCHIVE_ROOT):
        rel = photo_path.relative_to(ARCHIVE_ROOT)
        rel_str = str(rel)
        filename = photo_path.name

        try:
            file_size_kb = round(photo_path.stat().st_size / 1024, 1)
        except OSError:
            file_size_kb = None

        w, h, ar, fmt, is_gray, avg_sat, color_pct = analyze_image(photo_path)

        folder_top, folder_decade, folder_decade_int, folder_year, folder_year_label = \
            parse_folder_signals(rel_str)

        (filename_decade, filename_year, filename_month,
         is_scan_date, is_back, is_front, scan_sequence, subject_label) = \
            parse_filename_signals(filename)

        year_min, year_max, year_est, confidence = synthesize_date(
            folder_decade_int, folder_year, filename_year, filename_decade, is_scan_date
        )

        try:
            conn.execute("""
                INSERT OR REPLACE INTO photos (
                    path, filename, rel_path, file_size_kb,
                    width, height, aspect_ratio, format_type,
                    is_grayscale, avg_saturation, color_pixels_pct,
                    folder_top, folder_decade, folder_decade_int, folder_year, folder_year_label,
                    filename_year, filename_decade, filename_month,
                    is_scan_date, subject_label, is_back, is_front, scan_sequence,
                    year_min, year_max, year_est, date_confidence
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, (
                str(photo_path), filename, rel_str, file_size_kb,
                w, h, ar, fmt,
                is_gray, avg_sat, color_pct,
                folder_top, folder_decade, folder_decade_int, folder_year, folder_year_label,
                filename_year, filename_decade, filename_month,
                is_scan_date, subject_label, is_back, is_front, scan_sequence,
                year_min, year_max, year_est, confidence,
            ))
            processed += 1
            if processed % 500 == 0:
                conn.commit()
                print(f"  {processed:,} photos catalogued...", flush=True)
        except Exception as e:
            errors += 1
            print(f"  DB error {rel_str}: {e}")

    conn.commit()
    conn.close()
    print(f"\nDone. {processed:,} photos catalogued, {errors} errors.")
    print(f"Query with: sqlite3 '{DB_PATH}'")


if __name__ == "__main__":
    build_catalog()
