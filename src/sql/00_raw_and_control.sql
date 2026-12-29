-- =============================================================================
-- 00_raw_and_control.sql
-- Purpose: Verify required raw and control tables exist before staging builds.
-- Guarantees raw_agmarknet and raw_opening_stock exist (empty until loaded)
-- so downstream SQL runs cleanly even before external inputs arrive.
-- =============================================================================

CREATE TABLE IF NOT EXISTS raw_agmarknet (
    market_raw VARCHAR,
    variety_raw VARCHAR,
    grade_raw VARCHAR,
    price_date_raw VARCHAR,
    min_price_raw VARCHAR,
    modal_price_raw VARCHAR,
    max_price_raw VARCHAR,
    arrivals_raw VARCHAR,
    arrivals_unit_raw VARCHAR,
    data_source VARCHAR,
    download_date VARCHAR,
    source_file VARCHAR
);

CREATE TABLE IF NOT EXISTS raw_opening_stock (
    chamber_raw VARCHAR,
    variety_raw VARCHAR,
    grade_raw VARCHAR,
    qty_qtl_raw VARCHAR,
    cost_per_qtl_raw VARCHAR
);

CREATE OR REPLACE VIEW v_reconciliation_by_file AS
SELECT
    source_file,
    COUNT(*) AS rows_in_file,
    COALESCE(SUM(CASE WHEN status = 'loaded' THEN 1 ELSE 0 END), 0) AS loaded_clean_rows,
    COALESCE(SUM(CASE WHEN status = 'loaded with correction' THEN 1 ELSE 0 END), 0) AS loaded_corrected_rows,
    COALESCE(SUM(CASE WHEN status = 'set aside' THEN 1 ELSE 0 END), 0) AS set_aside_rows,
    COUNT(*) - COALESCE(SUM(CASE
        WHEN status IN ('loaded', 'loaded with correction', 'set aside') THEN 1 ELSE 0
    END), 0) AS gap
FROM ledger_disposition
GROUP BY source_file
ORDER BY source_file;
