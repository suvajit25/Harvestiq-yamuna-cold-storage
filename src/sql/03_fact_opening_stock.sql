-- =============================================================================
-- 03_fact_opening_stock.sql
-- Purpose: Store 1 December 2025 opening stock per chamber, variety, and grade
-- as supplied by the client (D-07, Open Point 1). Empty until supplied.
-- =============================================================================

CREATE OR REPLACE TABLE fact_opening_stock AS
SELECT
    'OPEN-' || LPAD(CAST(ROW_NUMBER() OVER (ORDER BY mc.chamber_id, mv.variety_std, mg.grade_std) AS VARCHAR), 4, '0') AS opening_lot_id,
    DATE '2025-12-01' AS stock_date,
    mc.chamber_id,
    mv.variety_std,
    mg.grade_std,
    TRY_CAST(NULLIF(TRIM(o.qty_qtl_raw), '') AS DOUBLE) AS qty_qtl,
    TRY_CAST(NULLIF(TRIM(o.cost_per_qtl_raw), '') AS DOUBLE) AS cost_per_qtl
FROM raw_opening_stock o
LEFT JOIN map_chamber mc
  ON COALESCE(LOWER(TRIM(o.chamber_raw)), '') = LOWER(TRIM(mc.raw_chamber_norm))
LEFT JOIN map_variety mv
  ON COALESCE(LOWER(TRIM(o.variety_raw)), '') = LOWER(TRIM(mv.raw_variety_norm))
LEFT JOIN map_grade mg
  ON COALESCE(LOWER(TRIM(o.grade_raw)), '') = LOWER(TRIM(mg.raw_grade_norm))
WHERE TRY_CAST(NULLIF(TRIM(o.qty_qtl_raw), '') AS DOUBLE) > 0;
