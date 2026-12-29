-- =============================================================================
-- 02_dimensions.sql
-- Purpose: Build conformed dimensions (calendar, chamber, market, buyer, farmer).
-- dim_party_buyer uses normalised name keys (D-08, A-15), 5 rows total.
-- dim_party_farmer stores codes only, with zero names, mobiles, or villages (A-19).
-- =============================================================================

CREATE OR REPLACE TABLE dim_calendar AS
SELECT
    gs::DATE AS cal_date,
    DATE_TRUNC('month', gs)::DATE AS month_start,
    STRFTIME(gs, '%Y-%m') AS year_month,
    STRFTIME(gs, '%G-W%V') AS iso_week,
    EXTRACT('year' FROM gs)::INTEGER AS cal_year,
    EXTRACT('month' FROM gs)::INTEGER AS cal_month,
    (gs::DATE BETWEEN DATE '2026-03-01' AND DATE '2026-11-30') AS is_storage_cost_month
FROM GENERATE_SERIES(DATE '2025-12-01', DATE '2026-11-30', INTERVAL 1 DAY) AS t(gs)
ORDER BY cal_date;

CREATE OR REPLACE TABLE dim_chamber AS
SELECT DISTINCT
    chamber_id,
    chamber_label,
    (LOWER(is_known_chamber) = 'true') AS is_known_chamber
FROM map_chamber
ORDER BY CASE WHEN chamber_id = 'UNKNOWN' THEN 99 ELSE TRY_CAST(chamber_id AS INTEGER) END;

CREATE OR REPLACE TABLE dim_market AS
SELECT DISTINCT
    market_std,
    NULLIF(benchmark_market, '') AS benchmark_market,
    NULLIF(agmarknet_market_name, '') AS agmarknet_market_name,
    (LOWER(is_in_scope) = 'true') AS is_in_scope
FROM map_market
ORDER BY market_std;

CREATE OR REPLACE TABLE dim_party_buyer AS
SELECT
    buyer_key,
    MIN(buyer_name_std) AS buyer_name_std,
    STRING_AGG(raw_buyer_norm, ' | ' ORDER BY raw_buyer_norm) AS raw_aliases,
    BOOL_OR(LOWER(is_merged_alias) = 'true') AS includes_merged_alias
FROM map_buyer_alias
GROUP BY buyer_key
ORDER BY buyer_key;

CREATE OR REPLACE TABLE dim_party_farmer AS
SELECT
    farmer_code,
    MIN(farmer_code_source) AS primary_code_source,
    MIN(txn_date) AS first_txn_date,
    MAX(txn_date) AS last_txn_date,
    COUNT(*) AS total_purchase_txns
FROM stg_ledger
WHERE disposition_status IN ('loaded', 'loaded with correction')
  AND txn_type = 'purchase'
  AND farmer_code IS NOT NULL
GROUP BY farmer_code
ORDER BY farmer_code;
