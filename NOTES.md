# Sargent Family Archive — Dating Project

## Overview
~9,800 scanned family photos spanning 1800s–2010s, stored at:
`/home/fsargent/media/external-ssd/Sargent Family Archive/Master Photo Library`

**Goal:** Fix chronology so Google Photos shows the correct timeline, not scan dates (2019).

## Family Birthdays (dating anchors for face age estimation)
| Name | Nickname | Birthday |
|------|----------|----------|
| Stefan Sargent | Dad | 27 December 1936 |
| Tricia Rose | Mum | 2 September 1947 |
| Will Sargent | Will | 20 November 1974 |
| Claudia Lang | Cissy | 21 September 1976 |
| Felix Sargent | Felix | 26 December 1985 |

## Archive Structure
```
Master Photo Library/
├── 1 Unsorted/          468 images  — no date
├── 1800s/               4   images
├── 1900s/               12  images
├── 1910s/               26  images
├── 1920s/               33  images
├── 1930s/               431 images
├── 1940s/               10  images
├── 1950s/               156 images  — has year subfolders (1950–1959)
├── 1960s/               601 images  — year subfolders + loose decade files
├── 1970s/               2627 images — year subfolders + loose decade files
├── 1980s/               1311 images — year subfolders
├── 1990s/               1062 images — year subfolders
├── 2000s/               1817 images — year subfolders
├── 2010s/               44  images
├── Bronstein Family Photos/ 562 images — well-dated subfolders
├── Letters/             87  images
└── Scanned/             6750 images — LARGEST unsorted batch, sequential numbering
```

## Key Observations

### Filename patterns
- `20190901_XXX.jpg`, `20190904_XXX.jpg` = scanned September 2019 (scanner date, not photo date)
- `XXXX_a.jpg` = front of photo
- `XXXX_b.jpg` = **back of photo** — often has handwritten dates → OCR target
- `1960s_Black_and_White_0001.jpg` = era encoded in name
- `1970s_Claudia_Baby_0001.jpg` = era + subject in name
- `1976_Sargent_Home_Photos_0001.jpg` = exact year in name
- `APS_XXXX_a.jpg` = APS film format (1996–2011)
- `00000XXX.jpg` = sequential scan numbers from Scanned/ and spread across decades

### Image era signatures
- **Aspect ratio:**
  - ~1:1 square → Kodak Instamatic (1963–early 1980s)
  - ~0.75 portrait / 1.5 landscape → standard 35mm
  - < 0.70 tall portrait → older large-format (pre-1950s)
  - > 2.0 panoramic → contact strip scan
- **Color:**
  - < 8% colored pixels → true B&W or B&W era
  - 40–80% colored pixels → color print era (1970s+)
  - Warm faded cast → Kodachrome/Ektachrome (1960s–1980s)

### The 1960-1-1 problem
Photos dated "1960-01-01" (or similar) have decade-wide estimates only.
These are marked `date_confidence = 'decade'` in the DB.

## Phases

### Phase 1 — Catalog (DONE)
- Script: `build_catalog.py`
- Output: `catalog.db` (SQLite)
- Non-destructive, read-only analysis

### Phase 2 — EXIF Date Injection (TODO)
- Write `DateTimeOriginal` EXIF into all photos based on `year_est`
- Tool: `piexif` (Python) or install `exiftool`
- Google Photos sorts on this field
- Plan: use `YYYY:01:01 00:00:00` for decade estimates, exact date when known
- **Do not overwrite files that already have meaningful EXIF dates**

### Phase 3 — Photo Back OCR (TODO)
- Run `tesseract` on all `_b.jpg` files
- Extract handwritten date strings
- Update DB with `ocr_text` and re-synthesise dates where OCR gives a year
- Script: `ocr_backs.py` (to write)
- Tesseract install: `sudo apt install tesseract-ocr python3-pytesseract`

### Phase 4 — Visual Era Clustering for Scanned/ (TODO)
- 6,750 images in sequential scan number order
- Use color + aspect + grain analysis to cluster into era groups
- Sequential scans from same session likely have same visual signature
- Script: `cluster_scanned.py` (to write)

### Phase 5 — Face Analysis (TODO)
- Detect faces, cluster by identity
- Estimate age at photo time
- Cross-reference with family birthdays to date photos
- Libraries: `deepface` or `insightface` (~1GB download)
- Script: `face_analysis.py` (to write)

### Phase 6 — Google Photos Upload (TODO)
- Upload with correct EXIF dates
- Tools: `gphotos-sync` or Google Photos API
- Verify date ordering in Google Photos after upload

## Status
- [x] Phase 1: Catalog built (catalog.db)
- [ ] Phase 2: EXIF injection  ← **needs `exiftool`: `sudo apt install libimage-exiftool-perl`**
- [ ] Phase 3: Back OCR       ← **needs `tesseract`: `sudo apt install tesseract-ocr python3-pytesseract`**
- [x] Phase 4: Visual clustering of Scanned/ (`cluster_scanned.py` — run 2026-05-30)
- [ ] Phase 5: Face analysis
- [ ] Phase 6: Google Photos upload

### Phase 4 results (2026-05-30)
Catalog confidence breakdown after clustering:
| Confidence      | Count |
|-----------------|-------|
| year            | 3,375 |
| visual_estimate | 2,254 |
| decade          | 1,214 |
| unknown         | 1,148 |
| year_approx     |     5 |

- All 1,148 remaining `unknown` records are **photo backs** (is_back=1) — intentionally excluded, awaiting Phase 3 OCR
- 173 photos in `2000s/` folders were wrongly `unknown` due to DECADE_RE regex bug; fixed to `decade` by cluster_scanned.py
- DECADE_RE in build_catalog.py also patched to match 2000s/2010s (takes effect on next catalog rebuild)
- `visual_rationale` column added to `photos` table, storing the heuristic applied to each photo

## Database
```
sqlite3 '/home/fsargent/media/external-ssd/Sargent Family Archive/catalog.db'
```
Key tables: `photos`, `family_members`
Key fields: `year_est`, `date_confidence`, `is_back`, `is_grayscale`, `format_type`, `scan_sequence`
See `queries.sql` for useful queries.

## Archive Landscape (IMPORTANT — read this before touching files)

There are **three copies** of the archive on this machine:

### Copy A — SSD "Master Photo Library" ← currently catalogued
`/home/fsargent/media/external-ssd/Sargent Family Archive/Master Photo Library`
- **~7,996 real photos** (30GB)
- Also contains **8,005 macOS sidecar files** (`._*.jpg`) — these are NOT photos, delete them
- **Missing 319 photos** that exist on the gdrive copy (all from Jenn's CD Backups)
- Has the most careful manual organization (year-level subfolders, event labels)
- Has macOS `._*` pollution from being stored on an exFAT drive

### Copy B — gdrive-mirror (× 2, identical)
`/home/fsargent/media/media1/gdrive-mirror/Family Docs/Sargent Family Photos Archive - moved to icloud`
`/home/fsargent/media/external-ssd/gdrive-mirror/Family Docs/Sargent Family Photos Archive - moved to icloud`
- **~8,322 real photos** (31GB) — has 319 MORE photos than the SSD master
- No sidecar pollution
- The extra 319 files are in `Jenn's CD Backups/PICTURES/` using a different naming convention (`001_1A.JPG` format) — these were never integrated into the organized folder structure
- Folder name says "moved to icloud" — the iCloud copy (the intended canonical version) is NOT accessible from this Linux machine
- Both gdrive copies are byte-for-byte identical (synced mirrors)

### Copy C — Jenn's CD Backups (inside gdrive only)
270 images of Bronstein family (college, Paris, Jean's 50th birthday)

### What this means
- **No single copy is complete.** Copy A has the best organization; Copy B has 319 more photos.
- **The true canonical archive is probably on iCloud** (accessible from Felix's Mac) — we can't see it here.
- **Action needed**: merge Copy A + the missing 319 from Copy B, scrub the `._*` sidecars, then that's the master to work from.
- The catalog currently includes the 8,005 macOS sidecars — filter queries with `AND filename NOT LIKE '._%'`

### Catalog accuracy note
The catalog (`catalog.db`) was built from Copy A (SSD Master). It includes the 8,005 sidecar files.
Filter all queries with `WHERE filename NOT LIKE '._%'` to exclude them.
Total real photos in catalog: ~7,996.

## Notes / Open Questions
- **iCloud**: The definitive copy may be on iCloud, only accessible from Felix's Mac. Confirm before doing EXIF injection.
- Archive disk may not always be mounted; scripts should handle missing root gracefully
- `Scanned/` subfolder also has subfolders: `1970s/`, `1974_July/`, `2000s/`, `Uploaded/`
- Some decade folders have misplaced files (e.g., 1979_January files inside 1960s/ and 1950s/)
- `Bronstein Family Photos/` = Jennifer Bronstein's side of family, well-dated, likely lower priority
- The `Uploaded/` subfolder in Scanned/ contains sequential `0001_a.jpg` onwards — different scan batch
