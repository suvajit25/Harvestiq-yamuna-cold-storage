-- =============================================================================
-- 07_mart_payment_delay.sql
-- Purpose: Single-source-of-truth farmer and buyer payment delay measure (R14).
-- Blank, impossible, and pre-transaction PAY_DATE rows are retained with their
-- status flag and excluded from delay averages (A-09).
-- =============================================================================

CREATE OR REPLACE TABLE mart_payment_delay AS
SELECT
    source_file,
    source_row_num,
    txn_no,
    txn_date,
    txn_month AS year_month,
    txn_type,
    party_id,
    pay_date,
    pay_date_status,
    (pay_date_status = 'valid') AS is_included_in_delay_avg,
    CASE
        WHEN pay_date_status = 'valid' THEN DATEDIFF('day', txn_date, pay_date)
        ELSE NULL
    END AS payment_delay_days,
    CASE
        WHEN txn_type = 'purchase' AND pay_date_status = 'valid'
            THEN DATEDIFF('day', txn_date, pay_date)
        ELSE NULL
    END AS farmer_payment_delay_days,
    CASE
        WHEN txn_type = 'sale' AND pay_date_status = 'valid'
            THEN DATEDIFF('day', txn_date, pay_date)
        ELSE NULL
    END AS buyer_payment_delay_days
FROM fact_transaction;

CREATE OR REPLACE VIEW v_payment_delay_summary AS
SELECT
    year_month,
    txn_type,
    COUNT(*) AS total_txns,
    SUM(CASE WHEN is_included_in_delay_avg THEN 1 ELSE 0 END) AS valid_delay_txns,
    SUM(CASE WHEN NOT is_included_in_delay_avg THEN 1 ELSE 0 END) AS excluded_txns,
    ROUND(AVG(payment_delay_days), 2) AS avg_delay_days,
    MEDIAN(payment_delay_days) AS median_delay_days,
    MIN(payment_delay_days) AS min_delay_days,
    MAX(payment_delay_days) AS max_delay_days
FROM mart_payment_delay
GROUP BY year_month, txn_type
ORDER BY year_month, txn_type;
