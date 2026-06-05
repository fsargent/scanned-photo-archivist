-- Sargent Family Archive — Useful Queries
-- Run: sqlite3 /home/fsargent/media/external-ssd/Sargent\ Family\ Archive/catalog.db

-- ── Overview ──────────────────────────────────────────────────────────────────

-- Total photos by confidence tier
SELECT date_confidence, COUNT(*) AS n
FROM photos
GROUP BY date_confidence
ORDER BY n DESC;

-- Photos by decade (all confidence levels)
SELECT
    CASE
        WHEN year_est IS NULL THEN 'unknown'
        WHEN year_est < 1900 THEN '1800s'
        ELSE (year_est/10*10) || 's'
    END AS decade,
    COUNT(*) AS total,
    SUM(CASE WHEN date_confidence='year' THEN 1 ELSE 0 END) AS exact_year,
    SUM(CASE WHEN date_confidence='decade' THEN 1 ELSE 0 END) AS decade_only,
    SUM(CASE WHEN date_confidence='unknown' THEN 1 ELSE 0 END) AS unknown
FROM photos
GROUP BY decade
ORDER BY decade;

-- ── Problem sets ──────────────────────────────────────────────────────────────

-- Photos with no date signal at all (biggest problem)
SELECT rel_path, filename, folder_top, format_type, is_grayscale
FROM photos
WHERE date_confidence = 'unknown'
ORDER BY folder_top, filename
LIMIT 50;

-- Photos misplaced: filename year doesn't match folder decade
SELECT rel_path, folder_decade, filename_year, year_est
FROM photos
WHERE filename_year IS NOT NULL
  AND folder_decade_int IS NOT NULL
  AND (filename_year < folder_decade_int OR filename_year > folder_decade_int + 9)
ORDER BY rel_path;

-- Scan-date files (20190901_xxx) that still need real dating
SELECT rel_path, folder_top, folder_year, is_grayscale, format_type
FROM photos
WHERE is_scan_date = 1
ORDER BY folder_top, filename
LIMIT 50;

-- ── Image characteristic breakdowns ──────────────────────────────────────────

-- Aspect ratio / format distribution by era
SELECT
    COALESCE(folder_decade, 'unknown') AS decade,
    format_type,
    COUNT(*) AS n
FROM photos
GROUP BY decade, format_type
ORDER BY decade, n DESC;

-- B&W vs color by decade
SELECT
    COALESCE(folder_decade, 'unknown') AS decade,
    SUM(is_grayscale) AS bw,
    SUM(1 - COALESCE(is_grayscale, 0)) AS color_photo,
    COUNT(*) AS total,
    ROUND(100.0 * SUM(is_grayscale) / COUNT(*), 1) AS pct_bw
FROM photos
WHERE is_grayscale IS NOT NULL
GROUP BY decade
ORDER BY decade;

-- ── Back-of-photo candidates for OCR ─────────────────────────────────────────

-- Photo backs that might have handwritten dates
SELECT rel_path, folder_top, year_est, date_confidence
FROM photos
WHERE is_back = 1
ORDER BY date_confidence DESC, folder_top, filename
LIMIT 100;

-- Backs where the corresponding front exists
SELECT b.rel_path AS back, f.rel_path AS front, b.year_est, b.date_confidence
FROM photos b
JOIN photos f ON REPLACE(f.rel_path, '_a.', '_b.') = b.rel_path
WHERE b.is_back = 1
LIMIT 50;

-- ── Scanned/ folder sequential analysis ──────────────────────────────────────

-- Sequential scan number ranges and their image characteristics
SELECT
    (scan_sequence / 100) * 100 AS seq_block,
    COUNT(*) AS n,
    ROUND(AVG(is_grayscale), 2) AS avg_bw,
    ROUND(AVG(color_pixels_pct), 3) AS avg_color_pct,
    MIN(width) AS min_w, MAX(width) AS max_w
FROM photos
WHERE scan_sequence IS NOT NULL
GROUP BY seq_block
ORDER BY seq_block;

-- ── Square format photos (likely Instamatic era 1963-1982) ───────────────────

SELECT rel_path, year_est, date_confidence, is_grayscale, color_pixels_pct
FROM photos
WHERE format_type = 'square'
ORDER BY year_est, filename
LIMIT 50;

-- ── Family-referenced subjects ────────────────────────────────────────────────

SELECT subject_label, COUNT(*) AS n
FROM photos
WHERE subject_label IS NOT NULL AND subject_label != ''
GROUP BY subject_label
ORDER BY n DESC
LIMIT 50;

-- ── Google Photos prep ────────────────────────────────────────────────────────

-- Photos ready for EXIF date injection (year known, currently no EXIF date)
SELECT path, year_est, filename_month, date_confidence
FROM photos
WHERE year_est IS NOT NULL
  AND date_confidence IN ('year', 'year_approx')
ORDER BY year_est, filename_month;

-- Files that would get decade-midpoint dates (rough estimate)
SELECT COUNT(*), folder_decade
FROM photos
WHERE date_confidence = 'decade'
GROUP BY folder_decade;

-- ── Visual estimate breakdown (Phase 4) ──────────────────────────────────────

-- Visual estimates by decade and rationale
SELECT
    year_est / 10 * 10 || 's' AS decade,
    visual_rationale,
    COUNT(*) AS n
FROM photos
WHERE date_confidence = 'visual_estimate' AND filename NOT LIKE '._%'
GROUP BY decade, visual_rationale
ORDER BY decade, n DESC;

-- All confidence tiers — complete picture
SELECT date_confidence, COUNT(*) AS n
FROM photos WHERE filename NOT LIKE '._%' AND is_back = 0
GROUP BY date_confidence ORDER BY n DESC;
