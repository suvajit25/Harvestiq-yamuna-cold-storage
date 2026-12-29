-- =============================================================================
-- 05_fact_transaction.sql
-- Purpose: Curated transaction fact table containing only loaded ledger rows
-- (2,418 expected: loaded + loaded with correction). Excludes all 63 set-aside
-- rows and carries zero farmer names, mobile numbers, or villages.
-- =============================================================================

CREATE OR REPLACE TABLE fact_transaction AS
SELECT
    source_file,
    source_row_num,
    txn_no,
    txn_date,
    txn_month,
    txn_type,
    disposition_status,
    COALESCE(farmer_code, buyer_key) AS party_id,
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
    qty_qtl,
    bags_equiv,
    bags_raw,
    is_bags_qty_mismatch,
    is_qty_one,
    rate_per_qtl,
    is_rate_converted_from_kg,
    amount_inr,
    calc_value_inr,
    amount_diff_inr,
    amount_mismatch_flag,
    market_std,
    benchmark_market,
    agmarknet_market_name,
    is_market_in_scope,
    chamber_id,
    pay_date,
    pay_date_status,
    rotten_bags,
    rotten_writeoff_qtl,
    has_sprouting,
    has_loan_adjusted,
    has_chamber_shift,
    remarks_raw
FROM stg_ledger
WHERE disposition_status IN ('loaded', 'loaded with correction');
