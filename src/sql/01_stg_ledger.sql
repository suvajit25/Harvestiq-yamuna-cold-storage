-- =============================================================================
-- 01_stg_ledger.sql
-- Purpose: Standardise raw_ledger lines without dropping any raw row.
-- Parses 5 day-first date formats (A-01), converts QTY to quintals and RATE to
-- Rs/quintal (A-02), applies checked-in mapping tables (A-04, A-05, A-08, A-14,
-- D-02, D-03, D-04), flags AMOUNT diffs > 2% (A-03), parses PAY_DATE (A-09),
-- and extracts remark write-off counts and flags (A-13, D-06).
-- Note: PARTY_NAME, MOBILE, and VILLAGE are intentionally excluded past raw.
-- =============================================================================

CREATE OR REPLACE TABLE stg_ledger AS
WITH typed AS (
    SELECT
        r.source_file,
        r.source_row_num,
        TRIM(COALESCE(r.TXN_NO, '')) AS txn_no,
        TRIM(COALESCE(r.TXN_DATE, '')) AS txn_date_raw,
        TRIM(COALESCE(r.PAY_DATE, '')) AS pay_date_raw,
        TRIM(COALESCE(r.TYPE, '')) AS type_raw,
        TRIM(COALESCE(r.PARTY_CODE, '')) AS party_code_raw,
        TRIM(COALESCE(r.VARIETY, '')) AS variety_raw,
        TRIM(COALESCE(r.GRADE, '')) AS grade_raw,
        TRIM(COALESCE(r.UNIT, '')) AS unit_raw,
        TRIM(COALESCE(r.MARKET, '')) AS market_raw,
        TRIM(COALESCE(r.CHAMBER, '')) AS chamber_raw,
        TRIM(COALESCE(r.REMARKS, '')) AS remarks_raw,
        TRY_CAST(NULLIF(TRIM(COALESCE(r.QTY, '')), '') AS DOUBLE) AS qty_raw,
        TRY_CAST(NULLIF(TRIM(COALESCE(r.RATE, '')), '') AS DOUBLE) AS rate_raw,
        TRY_CAST(NULLIF(TRIM(COALESCE(r.AMOUNT, '')), '') AS DOUBLE) AS amount_inr,
        TRY_CAST(NULLIF(TRIM(COALESCE(r.BAGS, '')), '') AS DOUBLE) AS bags_raw,
        CASE
            WHEN REGEXP_MATCHES(TRIM(COALESCE(r.TXN_DATE, '')), '^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
                THEN TRY_STRPTIME(TRIM(r.TXN_DATE), '%Y-%m-%d')::DATE
            WHEN REGEXP_MATCHES(TRIM(COALESCE(r.TXN_DATE, '')), '^[0-9]{2}-[0-9]{2}-[0-9]{4}$')
                THEN TRY_STRPTIME(TRIM(r.TXN_DATE), '%d-%m-%Y')::DATE
            WHEN REGEXP_MATCHES(TRIM(COALESCE(r.TXN_DATE, '')), '^[0-9]{2}/[0-9]{2}/[0-9]{2}$')
                THEN TRY_STRPTIME(TRIM(r.TXN_DATE), '%d/%m/%y')::DATE
            WHEN REGEXP_MATCHES(TRIM(COALESCE(r.TXN_DATE, '')), '^[0-9]{1,2}-[A-Za-z]{3}-[0-9]{2}$')
                THEN TRY_STRPTIME(
                    CASE WHEN LENGTH(TRIM(r.TXN_DATE)) = 8 THEN '0' || TRIM(r.TXN_DATE) ELSE TRIM(r.TXN_DATE) END,
                    '%d-%b-%y'
                )::DATE
            ELSE NULL
        END AS txn_date,
        CASE
            WHEN TRIM(COALESCE(r.PAY_DATE, '')) = '' THEN NULL
            WHEN REGEXP_MATCHES(TRIM(r.PAY_DATE), '^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
                THEN TRY_STRPTIME(TRIM(r.PAY_DATE), '%Y-%m-%d')::DATE
            WHEN REGEXP_MATCHES(TRIM(r.PAY_DATE), '^[0-9]{2}-[0-9]{2}-[0-9]{4}$')
                THEN TRY_STRPTIME(TRIM(r.PAY_DATE), '%d-%m-%Y')::DATE
            WHEN REGEXP_MATCHES(TRIM(r.PAY_DATE), '^[0-9]{2}/[0-9]{2}/[0-9]{2}$')
                THEN TRY_STRPTIME(TRIM(r.PAY_DATE), '%d/%m/%y')::DATE
            WHEN REGEXP_MATCHES(TRIM(r.PAY_DATE), '^[0-9]{1,2}-[A-Za-z]{3}-[0-9]{2}$')
                THEN TRY_STRPTIME(
                    CASE WHEN LENGTH(TRIM(r.PAY_DATE)) = 8 THEN '0' || TRIM(r.PAY_DATE) ELSE TRIM(r.PAY_DATE) END,
                    '%d-%b-%y'
                )::DATE
            ELSE NULL
        END AS pay_date,
        mt.txn_type,
        mv.variety_std,
        mv.variety_detail,
        (LOWER(mv.is_uncertain_variety) = 'true') AS is_uncertain_variety,
        mg.grade_std,
        NULLIF(mg.benchmark_stat, '') AS benchmark_stat,
        (LOWER(mg.is_assumed) = 'true') AS is_grade_assumed,
        (LOWER(mg.is_unclassified) = 'true') AS is_grade_unclassified,
        mc.chamber_id,
        mm.market_std,
        NULLIF(mm.benchmark_market, '') AS benchmark_market,
        NULLIF(mm.agmarknet_market_name, '') AS agmarknet_market_name,
        (LOWER(mm.is_in_scope) = 'true') AS is_market_in_scope,
        mb.buyer_key,
        d.status AS disposition_status,
        d.rule_code AS disposition_rule_code,
        CASE WHEN mt.txn_type = 'purchase' THEN fb.farmer_code ELSE NULL END AS farmer_code,
        CASE WHEN mt.txn_type = 'purchase' THEN fb.farmer_code_source ELSE NULL END AS farmer_code_source,
        CASE
            WHEN mt.txn_type = 'sale' AND TRIM(COALESCE(r.PARTY_CODE, '')) <> ''
                THEN TRIM(r.PARTY_CODE)
            ELSE NULL
        END AS legacy_buyer_code
    FROM raw_ledger r
    JOIN ledger_disposition d
      ON r.source_file = d.source_file
     AND r.source_row_num = d.source_row_num
    LEFT JOIN map_type mt
      ON COALESCE(LOWER(TRIM(r.TYPE)), '') = LOWER(TRIM(mt.raw_type_norm))
    LEFT JOIN map_variety mv
      ON COALESCE(LOWER(TRIM(r.VARIETY)), '') = LOWER(TRIM(mv.raw_variety_norm))
    LEFT JOIN map_grade mg
      ON COALESCE(LOWER(TRIM(r.GRADE)), '') = LOWER(TRIM(mg.raw_grade_norm))
    LEFT JOIN map_chamber mc
      ON COALESCE(LOWER(TRIM(r.CHAMBER)), '') = LOWER(TRIM(mc.raw_chamber_norm))
    LEFT JOIN map_market mm
      ON COALESCE(LOWER(TRIM(r.MARKET)), '') = LOWER(TRIM(mm.raw_market_norm))
    LEFT JOIN map_buyer_alias mb
      ON mt.txn_type = 'sale'
     AND COALESCE(LOWER(TRIM(r.PARTY_NAME)), '') = LOWER(TRIM(mb.raw_buyer_norm))
    LEFT JOIN _farmer_code_bridge fb
      ON r.source_file = fb.source_file
     AND r.source_row_num = fb.source_row_num
),
converted AS (
    SELECT
        *,
        STRFTIME(txn_date, '%Y-%m') AS txn_month,
        CASE unit_raw
            WHEN 'Bags' THEN qty_raw * 0.5
            WHEN 'Qtl' THEN qty_raw
            WHEN 'Kg' THEN qty_raw / 100.0
            ELSE NULL
        END AS qty_qtl,
        CASE WHEN rate_raw < 100 THEN rate_raw * 100.0 ELSE rate_raw END AS rate_per_qtl,
        (rate_raw < 100) AS is_rate_converted_from_kg,
        CASE
            WHEN pay_date_raw = '' THEN 'blank_unpaid_or_unrecorded'
            WHEN pay_date IS NULL THEN 'impossible_blanked'
            WHEN pay_date < txn_date THEN 'before_txn_date_flagged'
            ELSE 'valid'
        END AS pay_date_status,
        COALESCE(
            TRY_CAST(NULLIF(REGEXP_EXTRACT(LOWER(remarks_raw), 'rotten[[:space:]]+([0-9]+)[[:space:]]+bags?', 1), '') AS INTEGER),
            0
        ) AS rotten_bags,
        CONTAINS(LOWER(remarks_raw), 'sprouting') AS has_sprouting,
        CONTAINS(LOWER(remarks_raw), 'loan adjusted') AS has_loan_adjusted,
        CONTAINS(LOWER(remarks_raw), 'shifted') AS has_chamber_shift,
        (qty_raw = 1) AS is_qty_one,
        (unit_raw = 'Bags' AND bags_raw IS NOT NULL AND bags_raw <> qty_raw) AS is_bags_qty_mismatch
    FROM typed
)
SELECT
    source_file,
    source_row_num,
    txn_no,
    txn_date,
    txn_month,
    txn_type,
    disposition_status,
    disposition_rule_code,
    farmer_code,
    farmer_code_source,
    buyer_key,
    legacy_buyer_code,
    variety_std,
    variety_detail,
    is_uncertain_variety,
    grade_std,
    benchmark_stat,
    is_grade_assumed,
    is_grade_unclassified,
    qty_raw,
    unit_raw,
    qty_qtl,
    qty_qtl / 0.5 AS bags_equiv,
    bags_raw,
    is_bags_qty_mismatch,
    is_qty_one,
    rate_raw,
    rate_per_qtl,
    is_rate_converted_from_kg,
    amount_inr,
    qty_qtl * rate_per_qtl AS calc_value_inr,
    amount_inr - (qty_qtl * rate_per_qtl) AS amount_diff_inr,
    (ABS(amount_inr - (qty_qtl * rate_per_qtl)) / NULLIF(qty_qtl * rate_per_qtl, 0) > 0.02) AS amount_mismatch_flag,
    market_std,
    benchmark_market,
    agmarknet_market_name,
    is_market_in_scope,
    chamber_id,
    pay_date,
    pay_date_status,
    rotten_bags,
    rotten_bags * 0.5 AS rotten_writeoff_qtl,
    has_sprouting,
    has_loan_adjusted,
    has_chamber_shift,
    remarks_raw
FROM converted;
