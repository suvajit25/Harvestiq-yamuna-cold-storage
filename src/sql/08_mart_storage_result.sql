-- =============================================================================
-- 08_mart_storage_result.sql
-- Purpose: Single-source-of-truth FIFO storage-loss and net-result mart
-- (R17, R18, D-01, D-06, D-07, A-10, A-11, A-12, A-13, A-16).
-- Formula:
--   result = sale_value - purchase_value_of_sold - storage_loss - chamber_cost
--   storage_loss = (weight_loss_qtl + remarks_writeoff_qtl) * purchase_rate_qtl
--   chamber_cost = 28 * (matched_qtl / 0.5) * storage_cost_months_mar_to_nov
-- Uncovered sales are emitted with NULL cost/result (never estimated).
-- =============================================================================

CREATE OR REPLACE TABLE mart_storage_result AS
WITH supply_raw AS (
    SELECT
        0 AS supply_priority,
        opening_lot_id AS lot_id,
        stock_date AS lot_date,
        chamber_id,
        variety_std,
        grade_std,
        qty_qtl AS lot_qty_qtl,
        cost_per_qtl AS purchase_rate_per_qtl,
        0.0 AS lot_rotten_writeoff_qtl,
        'opening_stock' AS lot_source,
        opening_lot_id AS tie_break
    FROM fact_opening_stock
    UNION ALL
    SELECT
        1 AS supply_priority,
        txn_no AS lot_id,
        txn_date AS lot_date,
        chamber_id,
        variety_std,
        grade_std,
        qty_qtl AS lot_qty_qtl,
        rate_per_qtl AS purchase_rate_per_qtl,
        rotten_writeoff_qtl AS lot_rotten_writeoff_qtl,
        'purchase' AS lot_source,
        source_file || ':' || LPAD(CAST(source_row_num AS VARCHAR), 6, '0') AS tie_break
    FROM fact_transaction
    WHERE txn_type = 'purchase'
),
supply AS (
    SELECT
        *,
        COALESCE(SUM(lot_qty_qtl) OVER (
            PARTITION BY variety_std, grade_std
            ORDER BY supply_priority, lot_date, tie_break
            ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
        ), 0.0) AS sup_start,
        SUM(lot_qty_qtl) OVER (
            PARTITION BY variety_std, grade_std
            ORDER BY supply_priority, lot_date, tie_break
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS sup_end
    FROM supply_raw
),
demand AS (
    SELECT
        txn_no AS sale_txn_no,
        txn_date AS sale_date,
        txn_month AS sale_month,
        variety_std,
        grade_std,
        market_std AS sale_market_std,
        qty_qtl AS sale_qty_qtl,
        rate_per_qtl AS sale_rate_per_qtl,
        rotten_writeoff_qtl AS sale_rotten_writeoff_qtl,
        COALESCE(SUM(qty_qtl) OVER (
            PARTITION BY variety_std, grade_std
            ORDER BY txn_date, source_file, source_row_num
            ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
        ), 0.0) AS dem_start,
        SUM(qty_qtl) OVER (
            PARTITION BY variety_std, grade_std
            ORDER BY txn_date, source_file, source_row_num
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS dem_end
    FROM fact_transaction
    WHERE txn_type = 'sale'
),
supply_totals AS (
    SELECT variety_std, grade_std, SUM(lot_qty_qtl) AS total_supply_qtl
    FROM supply_raw
    GROUP BY variety_std, grade_std
),
matched_raw AS (
    SELECT
        'matched' AS match_status,
        s.lot_id,
        s.lot_source,
        s.lot_date,
        STRFTIME(s.lot_date, '%Y-%m') AS lot_month,
        s.chamber_id,
        d.sale_txn_no,
        d.sale_date,
        d.sale_month,
        d.sale_market_std,
        d.variety_std,
        d.grade_std,
        LEAST(s.sup_end, d.dem_end) - GREATEST(s.sup_start, d.dem_start) AS sale_qty_allocated_qtl,
        s.lot_qty_qtl,
        s.purchase_rate_per_qtl,
        d.sale_rate_per_qtl,
        s.lot_rotten_writeoff_qtl * (
            (LEAST(s.sup_end, d.dem_end) - GREATEST(s.sup_start, d.dem_start)) / NULLIF(s.lot_qty_qtl, 0)
        ) AS remarks_writeoff_qtl,
        d.sale_rotten_writeoff_qtl * (
            (LEAST(s.sup_end, d.dem_end) - GREATEST(s.sup_start, d.dem_start)) / NULLIF(d.sale_qty_qtl, 0)
        ) AS sale_side_writeoff_ref_qtl,
        (s.lot_date > d.sale_date) AS is_purchase_after_sale,
        GREATEST(0, DATEDIFF('day', s.lot_date, d.sale_date)) / 30.0 AS months_held,
        GREATEST(
            0,
            DATEDIFF(
                'day',
                GREATEST(s.lot_date, DATE '2026-03-01'),
                LEAST(d.sale_date, DATE '2026-11-30')
            )
        ) / 30.0 AS storage_cost_months
    FROM supply s
    JOIN demand d
      ON s.variety_std = d.variety_std
     AND s.grade_std = d.grade_std
     AND s.sup_start < d.dem_end
     AND d.dem_start < s.sup_end
),
matched_calc AS (
    SELECT
        *,
        sale_qty_allocated_qtl * (
            LEAST(months_held, 4.0) * 0.01 + GREATEST(months_held - 4.0, 0.0) * 0.015
        ) AS weight_loss_qtl,
        sale_qty_allocated_qtl / 0.5 AS bags_in_store
    FROM matched_raw
)
SELECT
    match_status,
    lot_id,
    lot_source,
    lot_date,
    lot_month,
    chamber_id,
    sale_txn_no,
    sale_date,
    sale_month,
    sale_market_std,
    variety_std,
    grade_std,
    sale_qty_allocated_qtl,
    bags_in_store,
    months_held,
    storage_cost_months,
    is_purchase_after_sale,
    weight_loss_qtl,
    remarks_writeoff_qtl,
    sale_side_writeoff_ref_qtl,
    weight_loss_qtl + remarks_writeoff_qtl AS storage_loss_qtl,
    GREATEST(0.0, sale_qty_allocated_qtl - (weight_loss_qtl + remarks_writeoff_qtl)) AS sold_qtl_after_loss,
    purchase_rate_per_qtl,
    sale_rate_per_qtl,
    GREATEST(0.0, sale_qty_allocated_qtl - (weight_loss_qtl + remarks_writeoff_qtl)) * sale_rate_per_qtl AS sale_value_rs,
    GREATEST(0.0, sale_qty_allocated_qtl - (weight_loss_qtl + remarks_writeoff_qtl)) * purchase_rate_per_qtl AS purchase_value_sold_rs,
    (weight_loss_qtl + remarks_writeoff_qtl) * purchase_rate_per_qtl AS storage_loss_rs,
    28.0 * bags_in_store * storage_cost_months AS chamber_cost_rs,
    (
        GREATEST(0.0, sale_qty_allocated_qtl - (weight_loss_qtl + remarks_writeoff_qtl)) * sale_rate_per_qtl
        - GREATEST(0.0, sale_qty_allocated_qtl - (weight_loss_qtl + remarks_writeoff_qtl)) * purchase_rate_per_qtl
        - (weight_loss_qtl + remarks_writeoff_qtl) * purchase_rate_per_qtl
        - (28.0 * bags_in_store * storage_cost_months)
    ) AS net_storage_result_rs,
    (
        GREATEST(0.0, sale_qty_allocated_qtl - (weight_loss_qtl + remarks_writeoff_qtl)) * sale_rate_per_qtl
        - GREATEST(0.0, sale_qty_allocated_qtl - (weight_loss_qtl + remarks_writeoff_qtl)) * purchase_rate_per_qtl
        - (weight_loss_qtl + remarks_writeoff_qtl) * purchase_rate_per_qtl
        - (28.0 * bags_in_store * storage_cost_months)
    ) / NULLIF(sale_qty_allocated_qtl, 0) AS net_storage_result_per_lot_qtl
FROM matched_calc
UNION ALL
SELECT
    'sales not covered by stock' AS match_status,
    NULL AS lot_id,
    NULL AS lot_source,
    NULL AS lot_date,
    NULL AS lot_month,
    'UNKNOWN' AS chamber_id,
    d.sale_txn_no,
    d.sale_date,
    d.sale_month,
    d.sale_market_std,
    d.variety_std,
    d.grade_std,
    d.dem_end - GREATEST(d.dem_start, COALESCE(st.total_supply_qtl, 0.0)) AS sale_qty_allocated_qtl,
    NULL AS bags_in_store,
    NULL AS months_held,
    NULL AS storage_cost_months,
    NULL AS is_purchase_after_sale,
    NULL AS weight_loss_qtl,
    NULL AS remarks_writeoff_qtl,
    NULL AS sale_side_writeoff_ref_qtl,
    NULL AS storage_loss_qtl,
    NULL AS sold_qtl_after_loss,
    NULL AS purchase_rate_per_qtl,
    d.sale_rate_per_qtl,
    NULL AS sale_value_rs,
    NULL AS purchase_value_sold_rs,
    NULL AS storage_loss_rs,
    NULL AS chamber_cost_rs,
    NULL AS net_storage_result_rs,
    NULL AS net_storage_result_per_lot_qtl
FROM demand d
LEFT JOIN supply_totals st
  ON d.variety_std = st.variety_std
 AND d.grade_std = st.grade_std
WHERE d.dem_end > COALESCE(st.total_supply_qtl, 0.0);

CREATE OR REPLACE VIEW v_storage_result_monthly AS
SELECT
    sale_month,
    match_status,
    COUNT(*) AS line_count,
    ROUND(SUM(sale_qty_allocated_qtl), 2) AS allocated_qtl,
    ROUND(SUM(storage_loss_qtl), 2) AS storage_loss_qtl,
    ROUND(SUM(sale_value_rs), 2) AS sale_value_rs,
    ROUND(SUM(purchase_value_sold_rs), 2) AS purchase_value_sold_rs,
    ROUND(SUM(storage_loss_rs), 2) AS storage_loss_rs,
    ROUND(SUM(chamber_cost_rs), 2) AS chamber_cost_rs,
    ROUND(SUM(net_storage_result_rs), 2) AS net_storage_result_rs,
    ROUND(SUM(net_storage_result_rs) / NULLIF(SUM(sale_qty_allocated_qtl), 0), 2) AS net_storage_result_per_lot_qtl
FROM mart_storage_result
GROUP BY sale_month, match_status
ORDER BY sale_month, match_status;
