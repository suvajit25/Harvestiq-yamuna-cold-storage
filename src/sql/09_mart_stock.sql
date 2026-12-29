-- =============================================================================
-- 09_mart_stock.sql
-- Purpose: Monthly own-account stock by chamber (R16, D-05, A-18).
-- Reads FIFO lots from mart_storage_result plus unsold supply lots so a lot
-- remains in stock from its purchase month through its sale month inclusive.
-- Exposes uncovered sales per month separately (never given an invented cost).
-- =============================================================================

CREATE OR REPLACE TABLE mart_stock AS
WITH month_spines AS (
    SELECT DISTINCT
        month_start,
        year_month,
        LAST_DAY(month_start)::DATE AS month_end
    FROM dim_calendar
),
supply_raw AS (
    SELECT
        0 AS supply_priority,
        opening_lot_id AS lot_id,
        stock_date AS lot_date,
        chamber_id,
        variety_std,
        grade_std,
        qty_qtl AS lot_qty_qtl,
        0.0 AS lot_rotten_writeoff_qtl,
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
        rotten_writeoff_qtl AS lot_rotten_writeoff_qtl,
        source_file || ':' || LPAD(CAST(source_row_num AS VARCHAR), 6, '0') AS tie_break
    FROM fact_transaction
    WHERE txn_type = 'purchase'
),
supply_cum AS (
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
demand_totals AS (
    SELECT variety_std, grade_std, SUM(qty_qtl) AS total_demand_qtl
    FROM fact_transaction
    WHERE txn_type = 'sale'
    GROUP BY variety_std, grade_std
),
all_lots AS (
    SELECT
        lot_id,
        chamber_id,
        lot_date,
        sale_date AS end_date,
        sale_qty_allocated_qtl AS gross_qty_qtl,
        remarks_writeoff_qtl
    FROM mart_storage_result
    WHERE match_status = 'matched'
    UNION ALL
    SELECT
        s.lot_id,
        s.chamber_id,
        s.lot_date,
        DATE '2026-11-30' AS end_date,
        s.sup_end - GREATEST(s.sup_start, COALESCE(dt.total_demand_qtl, 0.0)) AS gross_qty_qtl,
        s.lot_rotten_writeoff_qtl * (
            (s.sup_end - GREATEST(s.sup_start, COALESCE(dt.total_demand_qtl, 0.0))) / NULLIF(s.lot_qty_qtl, 0)
        ) AS remarks_writeoff_qtl
    FROM supply_cum s
    LEFT JOIN demand_totals dt
      ON s.variety_std = dt.variety_std
     AND s.grade_std = dt.grade_std
    WHERE s.sup_end > COALESCE(dt.total_demand_qtl, 0.0)
),
lot_months AS (
    SELECT
        m.year_month,
        l.chamber_id,
        l.gross_qty_qtl,
        GREATEST(0, DATEDIFF('day', l.lot_date, LEAST(m.month_end, l.end_date))) / 30.0 AS months_held_to_date,
        l.remarks_writeoff_qtl
    FROM all_lots l
    JOIN month_spines m
      ON m.month_start >= DATE_TRUNC('month', l.lot_date)::DATE
     AND m.month_start <= DATE_TRUNC('month', GREATEST(l.lot_date, l.end_date))::DATE
)
SELECT
    year_month,
    chamber_id,
    ROUND(SUM(gross_qty_qtl), 2) AS gross_qty_in_stock_qtl,
    ROUND(SUM(GREATEST(
        0.0,
        gross_qty_qtl
        - gross_qty_qtl * (LEAST(months_held_to_date, 4.0) * 0.01 + GREATEST(months_held_to_date - 4.0, 0.0) * 0.015)
        - remarks_writeoff_qtl
    )), 2) AS after_loss_qty_in_stock_qtl,
    ROUND(SUM(GREATEST(
        0.0,
        gross_qty_qtl
        - gross_qty_qtl * (LEAST(months_held_to_date, 4.0) * 0.01 + GREATEST(months_held_to_date - 4.0, 0.0) * 0.015)
        - remarks_writeoff_qtl
    )) / 0.5, 1) AS bags_in_stock
FROM lot_months
GROUP BY year_month, chamber_id
ORDER BY year_month, chamber_id;

CREATE OR REPLACE VIEW v_uncovered_sales_by_month AS
SELECT
    sale_month AS year_month,
    COUNT(*) AS uncovered_sale_lines,
    ROUND(SUM(sale_qty_allocated_qtl), 2) AS sales_not_covered_by_stock_qtl
FROM mart_storage_result
WHERE match_status = 'sales not covered by stock'
GROUP BY sale_month
ORDER BY sale_month;
