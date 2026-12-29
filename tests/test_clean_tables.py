from pathlib import Path
import duckdb

DB_PATH = Path("data/processed/harvestiq.duckdb")


def test_fact_transaction_matches_loaded_disposition_count():
    con = duckdb.connect(str(DB_PATH), read_only=True)
    loaded_disp = con.execute("""
        SELECT COUNT(*)
        FROM ledger_disposition
        WHERE status IN ('loaded', 'loaded with correction')
    """).fetchone()[0]
    fact_n = con.execute("SELECT COUNT(*) FROM fact_transaction").fetchone()[0]
    con.close()
    assert fact_n == loaded_disp == 2418


def test_no_pii_columns_outside_raw_ledger():
    con = duckdb.connect(str(DB_PATH), read_only=True)
    leaked = con.execute("""
        SELECT table_name, column_name
        FROM information_schema.columns
        WHERE table_schema = 'main'
          AND table_name NOT IN ('raw_ledger')
          AND LOWER(column_name) IN ('party_name', 'mobile', 'village')
    """).fetchall()
    con.close()
    assert leaked == []


def test_dim_party_buyer_has_five_normalised_buyers_and_all_sales_mapped():
    con = duckdb.connect(str(DB_PATH), read_only=True)
    buyer_n = con.execute("SELECT COUNT(*) FROM dim_party_buyer").fetchone()[0]
    unmapped_sales = con.execute("""
        SELECT COUNT(*) FROM fact_transaction
        WHERE txn_type = 'sale' AND buyer_key IS NULL
    """).fetchone()[0]
    missing_farmers = con.execute("""
        SELECT COUNT(*) FROM fact_transaction
        WHERE txn_type = 'purchase' AND farmer_code IS NULL
    """).fetchone()[0]
    con.close()
    assert buyer_n == 5
    assert unmapped_sales == 0
    assert missing_farmers == 0


def test_dim_calendar_covers_full_year_and_storage_cost_window():
    con = duckdb.connect(str(DB_PATH), read_only=True)
    days, min_dt, max_dt, cost_months = con.execute("""
        SELECT
            COUNT(*),
            MIN(cal_date),
            MAX(cal_date),
            COUNT(DISTINCT CASE WHEN is_storage_cost_month THEN year_month END)
        FROM dim_calendar
    """).fetchone()
    con.close()
    assert days == 365
    assert str(min_dt) == "2025-12-01"
    assert str(max_dt) == "2026-11-30"
    assert cost_months == 9


def test_fifo_sales_conservation_and_gap():
    con = duckdb.connect(str(DB_PATH), read_only=True)
    tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
    if "mart_storage_result" not in tables:
        con.close()
        return
    purch_qtl, sale_qtl = con.execute("""
        SELECT
            SUM(CASE WHEN txn_type = 'purchase' THEN qty_qtl ELSE 0 END),
            SUM(CASE WHEN txn_type = 'sale' THEN qty_qtl ELSE 0 END)
        FROM fact_transaction
    """).fetchone()
    fifo_qtl, uncov_null_costs = con.execute("""
        SELECT
            SUM(sale_qty_allocated_qtl),
            COALESCE(SUM(CASE
                WHEN match_status = 'sales not covered by stock' AND net_storage_result_rs IS NOT NULL
                THEN 1 ELSE 0
            END), 0)
        FROM mart_storage_result
    """).fetchone()
    con.close()
    assert abs((purch_qtl - sale_qtl) - (-44600.0)) < 0.01
    assert abs(fifo_qtl - sale_qtl) < 0.01
    assert uncov_null_costs == 0


def test_payment_delay_excludes_invalid_dates():
    con = duckdb.connect(str(DB_PATH), read_only=True)
    tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
    if "mart_payment_delay" not in tables:
        con.close()
        return
    bad = con.execute("""
        SELECT COUNT(*)
        FROM mart_payment_delay
        WHERE (pay_date_status <> 'valid' AND payment_delay_days IS NOT NULL)
           OR (payment_delay_days < 0)
    """).fetchone()[0]
    con.close()
    assert bad == 0


def test_price_gap_keeps_all_txns_and_azadpur_unmatched():
    con = duckdb.connect(str(DB_PATH), read_only=True)
    tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
    if "mart_price_gap" not in tables:
        con.close()
        return
    pg_txns, fact_txns, azadpur_bad = con.execute("""
        SELECT
            (SELECT SUM(txn_count) FROM mart_price_gap),
            (SELECT COUNT(*) FROM fact_transaction),
            (SELECT COUNT(*) FROM mart_price_gap
             WHERE market_std = 'Azadpur' AND match_status <> 'unmatched')
    """).fetchone()
    con.close()
    assert pg_txns == fact_txns
    assert azadpur_bad == 0
