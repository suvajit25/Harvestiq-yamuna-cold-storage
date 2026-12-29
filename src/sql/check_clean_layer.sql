-- 1. Core table row counts
SELECT 'raw_ledger' AS tbl, COUNT(*) AS rows FROM raw_ledger
UNION ALL SELECT 'ledger_disposition', COUNT(*) FROM ledger_disposition
UNION ALL SELECT 'stg_ledger', COUNT(*) FROM stg_ledger
UNION ALL SELECT 'fact_transaction', COUNT(*) FROM fact_transaction
UNION ALL SELECT 'dim_party_farmer', COUNT(*) FROM dim_party_farmer
UNION ALL SELECT 'dim_party_buyer', COUNT(*) FROM dim_party_buyer
UNION ALL SELECT 'dim_chamber', COUNT(*) FROM dim_chamber
UNION ALL SELECT 'dim_market', COUNT(*) FROM dim_market
UNION ALL SELECT 'dim_calendar', COUNT(*) FROM dim_calendar
UNION ALL SELECT 'fact_opening_stock', COUNT(*) FROM fact_opening_stock
UNION ALL SELECT 'fact_public_price', COUNT(*) FROM fact_public_price;

-- 2. Verify zero PII columns exist past raw_ledger
SELECT table_name, column_name
FROM information_schema.columns
WHERE table_schema = 'main'
  AND table_name NOT IN ('raw_ledger')
  AND LOWER(column_name) IN ('party_name', 'mobile', 'village');

-- 3. Verify buyer mapping totals (D-08, A-15)
SELECT b.buyer_key, b.buyer_name_std, COUNT(f.txn_no) AS sale_lines
FROM dim_party_buyer b
LEFT JOIN fact_transaction f
  ON f.buyer_key = b.buyer_key AND f.txn_type = 'sale'
GROUP BY b.buyer_key, b.buyer_name_std
ORDER BY b.buyer_key;

-- 4. Verify FIFO sale conservation (matched + uncovered = total sales Qtl)
SELECT
    ROUND((SELECT SUM(qty_qtl) FROM fact_transaction WHERE txn_type = 'sale'), 2) AS fact_sales_qtl,
    ROUND((SELECT SUM(sale_qty_allocated_qtl) FROM mart_storage_result), 2) AS fifo_allocated_qtl,
    ROUND(
        (SELECT SUM(qty_qtl) FROM fact_transaction WHERE txn_type = 'sale')
        - (SELECT SUM(sale_qty_allocated_qtl) FROM mart_storage_result),
        2
    ) AS diff_qtl;

-- 5. Verify price-gap match status breakdown (zero rows dropped)
SELECT match_status, COALESCE(unmatched_reason, 'ok') AS reason, COUNT(*) AS rows
FROM mart_price_gap
GROUP BY match_status, reason
ORDER BY match_status, reason;

-- 6. Verify payment delay inclusion flags
SELECT txn_type, pay_date_status, COUNT(*) AS rows
FROM mart_payment_delay
GROUP BY txn_type, pay_date_status
ORDER BY txn_type, pay_date_status;
