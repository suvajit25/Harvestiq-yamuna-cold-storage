-- =============================================================================
-- 06_mart_price_gap.sql
-- Purpose: Single-source-of-truth purchase and sale price-gap measure (R12, R13).
-- Uses D-02 (Direct -> Agra), A-14 (Azadpur unmatched), A-17 (most frequently
-- reported Agmarknet variety per market until Open Point 3 is answered).
-- Keeps unmatched rows in the table with an explicit unmatched_reason.
-- =============================================================================

CREATE OR REPLACE TABLE mart_price_gap AS
WITH top_variety AS (
    SELECT market_std, agmarknet_variety
    FROM (
        SELECT
            market_std,
            agmarknet_variety,
            COUNT(*) AS day_count,
            ROW_NUMBER() OVER (
                PARTITION BY market_std
                ORDER BY COUNT(*) DESC, agmarknet_variety ASC
            ) AS rn
        FROM fact_public_price
        GROUP BY market_std, agmarknet_variety
    )
    WHERE rn = 1
),
selected_public_price AS (
    SELECT
        p.market_std,
        p.price_date,
        p.agmarknet_variety,
        p.min_price_qtl,
        p.modal_price_qtl,
        p.max_price_qtl,
        p.arrivals_qtl
    FROM fact_public_price p
    JOIN top_variety tv
      ON p.market_std = tv.market_std
     AND p.agmarknet_variety = tv.agmarknet_variety
),
public_row_count AS (
    SELECT COUNT(*) AS n_public FROM fact_public_price
),
agg_txns AS (
    SELECT
        txn_type,
        txn_date,
        txn_month AS year_month,
        variety_std,
        grade_std,
        benchmark_stat,
        is_grade_unclassified,
        market_std,
        benchmark_market,
        COUNT(*) AS txn_count,
        SUM(qty_qtl) AS total_qty_qtl,
        SUM(rate_per_qtl * qty_qtl) / NULLIF(SUM(qty_qtl), 0) AS weighted_avg_rate_qtl
    FROM fact_transaction
    GROUP BY
        txn_type, txn_date, txn_month, variety_std, grade_std,
        benchmark_stat, is_grade_unclassified, market_std, benchmark_market
)
SELECT
    a.txn_type,
    a.txn_date,
    a.year_month,
    a.variety_std,
    a.grade_std,
    a.market_std,
    a.benchmark_market,
    a.benchmark_stat,
    a.txn_count,
    a.total_qty_qtl,
    a.weighted_avg_rate_qtl,
    pp.agmarknet_variety AS benchmark_variety,
    pp.modal_price_qtl AS benchmark_modal_price_qtl,
    CASE
        WHEN a.benchmark_market IS NULL OR a.is_grade_unclassified THEN NULL
        WHEN a.benchmark_stat = 'max' THEN pp.max_price_qtl
        WHEN a.benchmark_stat = 'modal' THEN pp.modal_price_qtl
        WHEN a.benchmark_stat = 'min' THEN pp.min_price_qtl
        ELSE NULL
    END AS benchmark_price_qtl,
    CASE
        WHEN a.benchmark_market IS NULL OR a.is_grade_unclassified OR pp.price_date IS NULL THEN NULL
        ELSE a.weighted_avg_rate_qtl - (
            CASE a.benchmark_stat
                WHEN 'max' THEN pp.max_price_qtl
                WHEN 'modal' THEN pp.modal_price_qtl
                WHEN 'min' THEN pp.min_price_qtl
            END
        )
    END AS gap_rs_per_qtl,
    CASE
        WHEN a.benchmark_market IS NULL OR a.is_grade_unclassified OR pp.price_date IS NULL THEN NULL
        ELSE 100.0 * (
            a.weighted_avg_rate_qtl - (
                CASE a.benchmark_stat
                    WHEN 'max' THEN pp.max_price_qtl
                    WHEN 'modal' THEN pp.modal_price_qtl
                    WHEN 'min' THEN pp.min_price_qtl
                END
            )
        ) / NULLIF(
            CASE a.benchmark_stat
                WHEN 'max' THEN pp.max_price_qtl
                WHEN 'modal' THEN pp.modal_price_qtl
                WHEN 'min' THEN pp.min_price_qtl
            END, 0
        )
    END AS gap_pct,
    CASE
        WHEN a.benchmark_market IS NULL THEN 'unmatched'
        WHEN a.is_grade_unclassified THEN 'unmatched'
        WHEN pc.n_public = 0 THEN 'unmatched'
        WHEN pp.price_date IS NULL THEN 'unmatched'
        ELSE 'matched'
    END AS match_status,
    CASE
        WHEN a.benchmark_market IS NULL THEN 'azadpur_out_of_scope'
        WHEN a.is_grade_unclassified THEN 'unclassified_grade_seed_size'
        WHEN pc.n_public = 0 THEN 'no_public_data_loaded'
        WHEN pp.price_date IS NULL THEN 'missing_market_day'
        ELSE NULL
    END AS unmatched_reason
FROM agg_txns a
CROSS JOIN public_row_count pc
LEFT JOIN selected_public_price pp
  ON a.benchmark_market = pp.market_std
 AND a.txn_date = pp.price_date
ORDER BY a.txn_date, a.txn_type, a.variety_std, a.grade_std, a.market_std;

CREATE OR REPLACE VIEW v_price_gap_unmatched AS
SELECT *
FROM mart_price_gap
WHERE match_status = 'unmatched';
