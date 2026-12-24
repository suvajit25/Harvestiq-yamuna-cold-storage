from pathlib import Path
import duckdb

DB_PATH = Path("data/processed/harvestiq.duckdb")


def test_every_raw_row_has_exactly_one_valid_status():
    con = duckdb.connect(str(DB_PATH), read_only=True)
    raw_count, distinct_keys, blank_count, invalid_count = con.execute("""
        SELECT
            COUNT(*),
            COUNT(DISTINCT source_file || ':' || CAST(source_row_num AS VARCHAR)),
            COALESCE(SUM(CASE WHEN status IS NULL OR TRIM(status) = '' THEN 1 ELSE 0 END), 0),
            COALESCE(SUM(CASE
                WHEN status NOT IN ('loaded', 'loaded with correction', 'set aside')
                     OR status IS NULL THEN 1 ELSE 0 END), 0)
        FROM raw_ledger
    """).fetchone()
    con.close()

    assert distinct_keys == raw_count
    assert blank_count == 0
    assert invalid_count == 0


def test_every_set_aside_row_has_written_reason():
    con = duckdb.connect(str(DB_PATH), read_only=True)
    sa_raw = con.execute(
        "SELECT COUNT(*) FROM raw_ledger WHERE status = 'set aside'"
    ).fetchone()[0]
    sa_tbl, missing_reason = con.execute("""
        SELECT
            COUNT(*),
            COALESCE(SUM(CASE WHEN reason_text IS NULL OR TRIM(reason_text) = '' THEN 1 ELSE 0 END), 0)
        FROM set_aside_rows
    """).fetchone()
    con.close()

    assert sa_tbl == sa_raw
    assert missing_reason == 0


def test_three_labels_add_up_to_total_with_no_gaps():
    con = duckdb.connect(str(DB_PATH), read_only=True)
    raw_total, sum_labels, gap = con.execute("""
        WITH status_counts AS (
            SELECT status, COUNT(*) AS n
            FROM raw_ledger
            GROUP BY status
        )
        SELECT
            (SELECT COUNT(*) FROM raw_ledger),
            COALESCE(SUM(n), 0),
            (SELECT COUNT(*) FROM raw_ledger) - COALESCE(SUM(n), 0)
        FROM status_counts
        WHERE status IN ('loaded', 'loaded with correction', 'set aside')
    """).fetchone()
    con.close()

    assert sum_labels == raw_total
    assert gap == 0


def test_ledger_disposition_matches_raw_ledger_status():
    con = duckdb.connect(str(DB_PATH), read_only=True)
    mismatches = con.execute("""
        SELECT COUNT(*)
        FROM raw_ledger r
        FULL OUTER JOIN ledger_disposition d
          ON r.source_file = d.source_file
         AND r.source_row_num = d.source_row_num
        WHERE r.status IS DISTINCT FROM d.status
    """).fetchone()[0]
    con.close()

    assert mismatches == 0
