# Sargent Family Archive — Continuation Prompt

Use this if you pick up this project without context.

---

You are helping Felix Sargent (`felix.sargent@gmail.com`) organise and date a family photo archive spanning the 1800s to 2010s.

## The goal
Fix the chronology of ~9,800 scanned family photos so they upload to Google Photos with correct dates (not 2019 scanner dates). The archive needs to end up in Google Photos with the right timeline.

## Where everything lives
- **Archive photos:** `/home/fsargent/media/external-ssd/Sargent Family Archive/Master Photo Library`
- **Project tools:** `/home/fsargent/media/archive-tools/`
- **SQLite catalog:** `/home/fsargent/media/external-ssd/Sargent Family Archive/catalog.db`
- **Project notes:** `/home/fsargent/media/archive-tools/NOTES.md`
- **Useful queries:** `/home/fsargent/media/archive-tools/queries.sql`

**Note:** Felix is unsure if the external SSD has the latest version of the archive. Verify the mount and check with him before doing destructive work.

## Family birthdays (dating anchors)
| Name | Nickname | Birthday |
|------|----------|----------|
| Stefan Sargent | Dad | 27 December 1936 |
| Tricia Rose | Mum | 2 September 1947 |
| Will Sargent | Will | 20 November 1974 |
| Claudia Lang | Cissy | 21 September 1976 |
| Felix Sargent | Felix | 26 December 1985 |

## Current status
Read `NOTES.md` for the full status. Short version:
- Phase 1 (catalog) is done — `catalog.db` has every photo with image analysis and date signals
- Phase 4 (visual era clustering) is done — all front photos now have at least a decade estimate
- Remaining `unknown` records are photo backs (is_back=1), awaiting Phase 3 OCR
- Next: Phase 2 (EXIF injection, needs exiftool), Phase 3 (back OCR, needs tesseract), Phase 5 (face recognition)

## Tool installs needed
- Phase 2: `sudo apt install libimage-exiftool-perl`
- Phase 3: `sudo apt install tesseract-ocr python3-pytesseract`

## Key technical context
- Photos named `20190901_XXX.jpg` were scanned in September 2019 — that's the scanner date, not the photo date
- `_a.jpg` = front of photo, `_b.jpg` = back (often has handwritten dates — OCR target)
- Square aspect ratio (~1:1) → likely Kodak Instamatic era (1963–early 1980s)
- `date_confidence` in the DB: `year` = known to exact year, `decade` = decade estimate only, `unknown` = no date signal
- The `Scanned/` folder has 6,750 images with sequential scan numbers but no date info in filenames

## How to query the catalog
```bash
sqlite3 '/home/fsargent/media/external-ssd/Sargent Family Archive/catalog.db'
```
See `/home/fsargent/media/archive-tools/queries.sql` for pre-written queries.

## Tools available on this system
- Python 3 with Pillow
- ffprobe
- No exiftool (not installed — use `piexif` Python library or install it)
- No tesseract yet (needed for Phase 3 OCR)
- No face recognition libraries yet (needed for Phase 5)

## Guiding principles
- **Non-destructive first:** catalog and analyze before touching any files
- **SQLite not CSV** for all structured data — queryable without writing Python
- **Confidence matters:** always store `date_confidence` so we know what's estimated vs known
- **Don't overwrite good data with bad:** if a photo has a real EXIF date, don't stomp it with a decade estimate
