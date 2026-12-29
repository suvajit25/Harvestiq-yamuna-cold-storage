-- =============================================================================
-- 04_fact_public_price.sql
-- Purpose: Standardise Agmarknet daily potato prices (Agra and Farrukhabad)
-- and audit missing market-days without silent gap-filling (Section 8).
-- =============================================================================

CREATE OR REPLACE TABLE fact_public_price AS
WITH parsed AS (
    SELECT
        CASE
            WHEN LOWER(TRIM(market_raw)) LIKE '%agra%' THEN 'Agra'
            WHEN LOWER(TRIM(market_raw)) LIKE '%farrukhabad%' THEN 'Farrukhabad'
            ELSE NULL
        END AS market_std,
        TRIM(COALESCE(variety_raw, '')) AS agmarknet_variety,
        TRIM(COALESCE(grade_raw, '')) AS agmarknet_grade,
        CASE
            WHEN REGEXP_MATCHES(TRIM(COALESCE(price_date_raw, '')), '^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
                THEN TRY_STRPTIME(TRIM(price_date_raw), '%Y-%m-%d')::DATE
            WHEN REGEXP_MATCHES(TRIM(COALESCE(price_date_raw, '')), '^[0-9]{2}-[0-9]{2}-[0-9]{4}$')
                THEN TRY_STRPTIME(TRIM(price_date_raw), '%d-%m-%Y')::DATE
            WHEN REGEXP_MATCHES(TRIM(COALESCE(price_date_raw, '')), '^[0-9]{2}/[0-9]{2}/[0-9]{4}$')
                THEN TRY_STRPTIME(TRIM(price_date_raw), '%d/%m/%Y')::DATE
            WHEN REGEXP_MATCHES(TRIM(COALESCE(price_date_raw, '')), '^[0-9]{1,2}-[A-Za-z]{3}-[0-9]{2}$')
                THEN TRY_STRPTIME(
                    CASE WHEN LENGTH(TRIM(price_date_raw)) = 8 THEN '0' || TRIM(price_date_raw) ELSE TRIM(price_date_raw) END,
                    '%d-%b-%y'
                )::DATE
            WHEN REGEXP_MATCHES(TRIM(COALESCE(price_date_raw, '')), '^[0-9]{1,2}-[A-Za-z]{3}-[0-9]{4}$')
                THEN TRY_STRPTIME(
                    CASE WHEN LENGTH(TRIM(price_date_raw)) = 10 THEN '0' || TRIM(price_date_raw) ELSE TRIM(price_date_raw) END,
                    '%d-%b-%Y'
                )::DATE
            ELSE NULL
        END AS price_date,
        TRY_CAST(NULLIF(REPLACE(TRIM(COALESCE(min_price_raw, '')), ',', ''), '') AS DOUBLE) AS min_price_qtl,
        TRY_CAST(NULLIF(REPLACE(TRIM(COALESCE(modal_price_raw, '')), ',', ''), '') AS DOUBLE) AS modal_price_qtl,
        TRY_CAST(NULLIF(REPLACE(TRIM(COALESCE(max_price_raw, '')), ',', ''), '') AS DOUBLE) AS max_price_qtl,
        TRY_CAST(NULLIF(REPLACE(TRIM(COALESCE(arrivals_raw, '')), ',', ''), '') AS DOUBLE) AS arrivals_raw_num,
        LOWER(TRIM(COALESCE(arrivals_unit_raw, ''))) AS arrivals_unit_raw,
        TRIM(COALESCE(data_source, '')) AS data_source,
        TRIM(COALESCE(download_date, '')) AS download_date,
        TRIM(COALESCE(source_file, '')) AS source_file
    FROM raw_agmarknet
)
SELECT
    market_std,
    agmarknet_variety,
    agmarknet_grade,
    price_date,
    min_price_qtl,
    modal_price_qtl,
    max_price_qtl,
    CASE
        WHEN arrivals_unit_raw LIKE '%tonne%' OR arrivals_unit_raw = 'mt' THEN arrivals_raw_num * 10.0
        WHEN arrivals_unit_raw LIKE '%kg%' THEN arrivals_raw_num / 100.0
        ELSE arrivals_raw_num
    END AS arrivals_qtl,
    arrivals_unit_raw,
    data_source,
    download_date,
    source_file
FROM parsed
WHERE market_std IN ('Agra', 'Farrukhabad')
  AND price_date IS NOT NULL
  AND min_price_qtl > 0
  AND modal_price_qtl >= min_price_qtl
  AND max_price_qtl >= modal_price_qtl
QUALIFY ROW_NUMBER() OVER (
    PARTITION BY market_std, agmarknet_variety, price_date
    ORDER BY download_date DESC, source_file DESC
) = 1;

CREATE OR REPLACE TABLE audit_missing_market_days AS
WITH tracked_markets AS (
    SELECT 'Agra' AS market_std
    UNION ALL
    SELECT 'Farrukhabad' AS market_std
),
reported_days AS (
    SELECT DISTINCT market_std, price_date
    FROM fact_public_price
)
SELECT
    tm.market_std,
    c.cal_date,
    c.year_month,
    'missing_no_report' AS day_status
FROM dim_calendar c
CROSS JOIN tracked_markets tm
LEFT JOIN reported_days r
  ON r.market_std = tm.market_std
 AND r.price_date = c.cal_date
WHERE r.price_date IS NULL
ORDER BY tm.market_std, c.cal_date;
