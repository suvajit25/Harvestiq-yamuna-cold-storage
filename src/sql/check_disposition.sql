-- 1. Status count query (starts with blank; blank = total before labelling, 0 after)
SELECT
    COALESCE(NULLIF(TRIM(status), ''), '(blank)') AS status_label,
    COUNT(*) AS row_count
FROM raw_ledger
GROUP BY 1
ORDER BY
    CASE COALESCE(NULLIF(TRIM(status), ''), '(blank)')
        WHEN '(blank)' THEN 0
        WHEN 'loaded' THEN 1
        WHEN 'loaded with correction' THEN 2
        WHEN 'set aside' THEN 3
        ELSE 4
    END;

-- 2. Verify every raw row has exactly one valid status label (zero blank, zero invalid)
SELECT
    COUNT(*) AS total_rows,
    COUNT(DISTINCT source_file || ':' || CAST(source_row_num AS VARCHAR)) AS unique_raw_keys,
    COALESCE(SUM(CASE WHEN status IS NULL OR TRIM(status) = '' THEN 1 ELSE 0 END), 0) AS blank_rows,
    COALESCE(SUM(CASE
        WHEN status NOT IN ('loaded', 'loaded with correction', 'set aside')
             OR status IS NULL
        THEN 1 ELSE 0
    END), 0) AS invalid_label_rows
FROM raw_ledger;

-- 3. Verify every set-aside row has a written reason in set_aside_rows
SELECT
    (SELECT COUNT(*) FROM raw_ledger WHERE status = 'set aside') AS set_aside_in_raw,
    COUNT(*) AS set_aside_in_table,
    COALESCE(SUM(CASE WHEN reason_text IS NULL OR TRIM(reason_text) = '' THEN 1 ELSE 0 END), 0) AS missing_reason_rows
FROM set_aside_rows;

-- 4. Overall 3-label sum check (gap must be 0)
SELECT
    COUNT(*) AS total_rows,
    COALESCE(SUM(CASE WHEN status = 'loaded' THEN 1 ELSE 0 END), 0) AS loaded_rows,
    COALESCE(SUM(CASE WHEN status = 'loaded with correction' THEN 1 ELSE 0 END), 0) AS loaded_with_correction_rows,
    COALESCE(SUM(CASE WHEN status = 'set aside' THEN 1 ELSE 0 END), 0) AS set_aside_rows,
    COUNT(*) - COALESCE(SUM(CASE
        WHEN status IN ('loaded', 'loaded with correction', 'set aside') THEN 1 ELSE 0
    END), 0) AS gap
FROM raw_ledger;

-- 5. Per-file 3-label breakdown (every file should show gap = 0)
SELECT
    source_file,
    COUNT(*) AS total_rows,
    COALESCE(SUM(CASE WHEN status = 'loaded' THEN 1 ELSE 0 END), 0) AS loaded_rows,
    COALESCE(SUM(CASE WHEN status = 'loaded with correction' THEN 1 ELSE 0 END), 0) AS loaded_with_correction_rows,
    COALESCE(SUM(CASE WHEN status = 'set aside' THEN 1 ELSE 0 END), 0) AS set_aside_rows,
    COUNT(*) - COALESCE(SUM(CASE
        WHEN status IN ('loaded', 'loaded with correction', 'set aside') THEN 1 ELSE 0
    END), 0) AS gap
FROM raw_ledger
GROUP BY source_file
ORDER BY source_file;
