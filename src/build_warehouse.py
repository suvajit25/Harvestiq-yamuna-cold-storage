from __future__ import annotations

import argparse
import hashlib
import hmac
import os
import re
import secrets
import sys
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = ROOT / "config"
SQL_DIR = ROOT / "src" / "sql"
RAW_DIR = ROOT / "data" / "raw"
STAGING_PARQUET = ROOT / "data" / "staging" / "ledger_raw.parquet"
AGMARKNET_DIR = RAW_DIR / "agmarknet"
OPENING_STOCK_CSV = RAW_DIR / "opening_stock.csv"
PROC_DIR = ROOT / "data" / "processed"
CURATED_DIR = PROC_DIR / "curated"
DB_PATH = PROC_DIR / "harvestiq.duckdb"
KEY_FILE = PROC_DIR / ".harvestiq_hmac_key"

PII_COL_NAMES = {"party_name", "mobile", "village"}
PHONE_RE = re.compile(r"\b[6-9]\d{9}\b")

SLICE_SQL_FILES = [
    "00_raw_and_control.sql",
    "01_stg_ledger.sql",
    "02_dimensions.sql",
    "03_fact_opening_stock.sql",
    "04_fact_public_price.sql",
    "05_fact_transaction.sql",
]
MART_SQL_FILES = [
    "06_mart_price_gap.sql",
    "07_mart_payment_delay.sql",
    "08_mart_storage_result.sql",
    "09_mart_stock.sql",
]


def load_hmac_key() -> bytes:
    """Load secret key from env var or gitignored local file (never hardcoded in repo)."""
    env_key = os.environ.get("HARVESTIQ_HMAC_KEY", "").strip()
    if env_key:
        return env_key.encode("utf-8")
    PROC_DIR.mkdir(parents=True, exist_ok=True)
    if KEY_FILE.exists():
        return KEY_FILE.read_text(encoding="utf-8").strip().encode("utf-8")
    new_key = secrets.token_hex(32)
    KEY_FILE.write_text(new_key, encoding="utf-8")
    print(f"Created local untracked HMAC key at {KEY_FILE.relative_to(ROOT)} (keep out of Git).")
    return new_key.encode("utf-8")


def norm_text(value: object) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    return " ".join(str(value).strip().lower().split())


def norm_mobile(value: object) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    digits = re.sub(r"\D", "", str(value).strip())
    return digits if digits else str(value).strip()


def load_config_tables(con: duckdb.DuckDBPyConnection) -> None:
    mappings = {
        "map_type": "type_mappings.csv",
        "map_variety": "variety_mappings.csv",
        "map_grade": "grade_mappings.csv",
        "map_chamber": "chamber_mappings.csv",
        "map_market": "market_mappings.csv",
        "map_buyer_alias": "buyer_aliases.csv",
    }
    for tbl, filename in mappings.items():
        path = CONFIG_DIR / filename
        if not path.exists():
            raise FileNotFoundError(f"Missing mapping file: {path}")
        df = pd.read_csv(path, dtype=str, keep_default_na=False)
        con.register(f"_{tbl}_df", df)
        con.execute(f"CREATE OR REPLACE TABLE {tbl} AS SELECT * FROM _{tbl}_df")
        con.unregister(f"_{tbl}_df")


def ensure_raw_and_disposition(con: duckdb.DuckDBPyConnection) -> str:
    """Prefer Mandeep's data/staging/ledger_raw.parquet; fall back to existing raw_ledger table."""
    existing_tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}

    if STAGING_PARQUET.exists():
        source_used = f"Mandeep's staging parquet ({STAGING_PARQUET.relative_to(ROOT)})"
        cols = [r[0] for r in con.execute(
            f"DESCRIBE SELECT * FROM read_parquet('{STAGING_PARQUET.as_posix()}')"
        ).fetchall()]
        has_src_file = "source_file" in cols
        has_src_row = "source_row_num" in cols
        src_file_expr = "source_file" if has_src_file else "'YCS_ledger_' || file_month || '.csv' AS source_file"
        src_row_expr = (
            "CAST(source_row_num AS INTEGER) AS source_row_num"
            if has_src_row
            else "CAST(SPLIT_PART(row_id, '-', 2) AS INTEGER) AS source_row_num"
        )
        status_expr = "COALESCE(status, '')" if "status" in cols else "''"
        extra_excludes = [c for c in ("source_file", "source_row_num", "status") if c in cols]
        exclude_clause = f"EXCLUDE ({', '.join(extra_excludes)})" if extra_excludes else ""
        con.execute(f"""
            CREATE OR REPLACE TABLE raw_ledger AS
            SELECT
                * {exclude_clause},
                {src_file_expr},
                {src_row_expr},
                {status_expr} AS status
            FROM read_parquet('{STAGING_PARQUET.as_posix()}')
        """)
    elif "raw_ledger" in existing_tables:
        source_used = "existing raw_ledger table in data/processed/harvestiq.duckdb"
    else:
        raise FileNotFoundError(
            "Neither data/staging/ledger_raw.parquet nor raw_ledger table found. "
            "Run Mandeep's src/load_raw.py or src/disposition.py first."
        )

    existing_tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
    raw_n = con.execute("SELECT COUNT(*) FROM raw_ledger").fetchone()[0]
    need_disp = "ledger_disposition" not in existing_tables
    if not need_disp:
        disp_n = con.execute("SELECT COUNT(*) FROM ledger_disposition").fetchone()[0]
        need_disp = (raw_n != disp_n)

    if not need_disp:
        con.execute("""
            UPDATE raw_ledger AS r
            SET status = d.status
            FROM ledger_disposition AS d
            WHERE r.source_file = d.source_file
              AND r.source_row_num = d.source_row_num
        """)
        blank_n = con.execute(
            "SELECT COUNT(*) FROM raw_ledger WHERE status IS NULL OR TRIM(status) = ''"
        ).fetchone()[0]
        need_disp = (blank_n > 0)

    if need_disp:
        sys.path.insert(0, str(ROOT / "src"))
        import disposition
        raw_df = con.execute("SELECT * FROM raw_ledger").df().fillna("")
        raw_labelled, disp_df, sa_df = disposition.assign_dispositions(raw_df)
        con.register("_raw_lab_df", raw_labelled[["source_file", "source_row_num", "status"]])
        con.register("_disp_df", disp_df)
        con.register("_sa_df", sa_df)
        con.execute("""
            UPDATE raw_ledger AS r
            SET status = l.status
            FROM _raw_lab_df AS l
            WHERE r.source_file = l.source_file
              AND r.source_row_num = l.source_row_num
        """)
        con.execute("CREATE OR REPLACE TABLE ledger_disposition AS SELECT * FROM _disp_df")
        con.execute("CREATE OR REPLACE TABLE set_aside_rows AS SELECT * FROM _sa_df")
        con.unregister("_raw_lab_df")
        con.unregister("_disp_df")
        con.unregister("_sa_df")

    return source_used


def load_optional_external_raw(con: duckdb.DuckDBPyConnection) -> tuple[int, int]:
    ag_files = sorted(AGMARKNET_DIR.glob("*.csv")) if AGMARKNET_DIR.exists() else []
    if ag_files:
        frames = []
        for f in ag_files:
            df = pd.read_csv(f, dtype=str, keep_default_na=False)
            cols_l = {c.strip().lower(): c for c in df.columns}

            def pick(*names: str) -> pd.Series:
                for n in names:
                    if n in cols_l:
                        return df[cols_l[n]].astype(str).str.strip()
                return pd.Series([""] * len(df))

            m_date = re.search(r"(\d{4}-\d{2}-\d{2})", f.name)
            dl_date = m_date.group(1) if m_date else ""
            src = (
                "ceda" if "ceda" in f.name.lower()
                else ("data_gov_in" if "gov" in f.name.lower() else "agmarknet_portal")
            )
            frames.append(pd.DataFrame({
                "market_raw": pick("market", "market name", "mandi"),
                "variety_raw": pick("variety"),
                "grade_raw": pick("grade"),
                "price_date_raw": pick("price_date", "arrival_date", "reported date", "date"),
                "min_price_raw": pick("min_price", "min price", "min_x0020_price"),
                "modal_price_raw": pick("modal_price", "modal price", "modal_x0020_price"),
                "max_price_raw": pick("max_price", "max price", "max_x0020_price"),
                "arrivals_raw": pick("arrivals", "arrivals (tonnes)", "arrival_quantity"),
                "arrivals_unit_raw": pick("arrivals_unit", "unit_of_arrivals"),
                "data_source": src,
                "download_date": dl_date,
                "source_file": f.name,
            }))
        ag_all = pd.concat(frames, ignore_index=True)
        con.register("_ag_df", ag_all)
        con.execute("CREATE OR REPLACE TABLE raw_agmarknet AS SELECT * FROM _ag_df")
        con.unregister("_ag_df")
        ag_n = len(ag_all)
    else:
        con.execute("""
            CREATE OR REPLACE TABLE raw_agmarknet (
                market_raw VARCHAR, variety_raw VARCHAR, grade_raw VARCHAR,
                price_date_raw VARCHAR, min_price_raw VARCHAR, modal_price_raw VARCHAR,
                max_price_raw VARCHAR, arrivals_raw VARCHAR, arrivals_unit_raw VARCHAR,
                data_source VARCHAR, download_date VARCHAR, source_file VARCHAR
            )
        """)
        ag_n = 0

    if OPENING_STOCK_CSV.exists():
        os_df = pd.read_csv(OPENING_STOCK_CSV, dtype=str, keep_default_na=False)
        con.register("_os_df", os_df)
        con.execute("CREATE OR REPLACE TABLE raw_opening_stock AS SELECT * FROM _os_df")
        con.unregister("_os_df")
        os_n = len(os_df)
    else:
        con.execute("""
            CREATE OR REPLACE TABLE raw_opening_stock (
                chamber_raw VARCHAR, variety_raw VARCHAR, grade_raw VARCHAR,
                qty_qtl_raw VARCHAR, cost_per_qtl_raw VARCHAR
            )
        """)
        os_n = 0

    return ag_n, os_n


def validate_raw_domains(con: duckdb.DuckDBPyConnection) -> None:
    checks = [
        ("TYPE", "map_type", "raw_type_norm", "TYPE"),
        ("VARIETY", "map_variety", "raw_variety_norm", "VARIETY"),
        ("GRADE", "map_grade", "raw_grade_norm", "GRADE"),
        ("CHAMBER", "map_chamber", "raw_chamber_norm", "CHAMBER"),
        ("MARKET", "map_market", "raw_market_norm", "MARKET"),
    ]
    for label, map_tbl, map_col, raw_col in checks:
        bad = con.execute(f"""
            SELECT DISTINCT COALESCE(LOWER(TRIM(r."{raw_col}")), '') AS val
            FROM raw_ledger r
            JOIN ledger_disposition d
              ON r.source_file = d.source_file AND r.source_row_num = d.source_row_num
            LEFT JOIN {map_tbl} m
              ON COALESCE(LOWER(TRIM(r."{raw_col}")), '') = COALESCE(LOWER(TRIM(m."{map_col}")), '')
            WHERE d.status IN ('loaded', 'loaded with correction')
              AND m."{map_col}" IS NULL
        """).fetchall()
        if bad:
            raise ValueError(f"CHECK FAILED: unmapped {label} value(s): {[b[0] for b in bad]}")

    blank_sale_mkt = con.execute("""
        SELECT COUNT(*)
        FROM raw_ledger r
        JOIN ledger_disposition d
          ON r.source_file = d.source_file AND r.source_row_num = d.source_row_num
        WHERE d.status IN ('loaded', 'loaded with correction')
          AND LOWER(TRIM(r.TYPE)) IN ('bikri', 'sale', 'nikasi-sale')
          AND (r.MARKET IS NULL OR TRIM(r.MARKET) = '')
    """).fetchone()[0]
    if blank_sale_mkt > 0:
        raise ValueError(f"CHECK FAILED: {blank_sale_mkt} loaded sale row(s) have blank MARKET")

    bad_buyers = con.execute("""
        SELECT COUNT(*)
        FROM raw_ledger r
        JOIN ledger_disposition d
          ON r.source_file = d.source_file AND r.source_row_num = d.source_row_num
        LEFT JOIN map_buyer_alias b
          ON COALESCE(LOWER(TRIM(r.PARTY_NAME)), '') = LOWER(TRIM(b.raw_buyer_norm))
        WHERE d.status IN ('loaded', 'loaded with correction')
          AND LOWER(TRIM(r.TYPE)) IN ('bikri', 'sale', 'nikasi-sale')
          AND b.buyer_key IS NULL
    """).fetchone()[0]
    if bad_buyers > 0:
        raise ValueError(
            f"CHECK FAILED: {bad_buyers} loaded sale row(s) contain buyer name(s) not in config/buyer_aliases.csv"
        )


def build_farmer_code_bridge(con: duckdb.DuckDBPyConnection, hmac_key: bytes) -> None:
    """Anonymize farmers in memory only: output holds codes, never names or mobile numbers (A-19)."""
    rows = con.execute("""
        SELECT
            r.source_file,
            r.source_row_num,
            COALESCE(r.PARTY_CODE, '') AS party_code,
            COALESCE(r.PARTY_NAME, '') AS party_name,
            COALESCE(r.MOBILE, '') AS mobile
        FROM raw_ledger r
        JOIN ledger_disposition d
          ON r.source_file = d.source_file AND r.source_row_num = d.source_row_num
        WHERE d.status IN ('loaded', 'loaded with correction')
          AND LOWER(TRIM(r.TYPE)) IN ('kharid', 'purchase', 'pur')
    """).fetchall()

    pair_to_codes: dict[tuple[str, str], set[str]] = {}
    for _, _, pcode, pname, mob in rows:
        code = pcode.strip()
        if code:
            pair_to_codes.setdefault((norm_text(pname), norm_mobile(mob)), set()).add(code)

    bridge = []
    for src_file, src_row, pcode, pname, mob in rows:
        code = pcode.strip()
        if code:
            bridge.append((src_file, int(src_row), code, "ledger_existing"))
            continue
        pair = (norm_text(pname), norm_mobile(mob))
        matches = pair_to_codes.get(pair, set())
        if len(matches) == 1:
            bridge.append((src_file, int(src_row), next(iter(matches)), "matched_name_mobile"))
        else:
            token = f"{pair[0]}|{pair[1]}".encode("utf-8")
            digest = hmac.new(hmac_key, token, hashlib.sha256).hexdigest()[:8].upper()
            bridge.append((src_file, int(src_row), f"F_HMAC_{digest}", "generated_hmac"))

    bridge_df = pd.DataFrame(
        bridge, columns=["source_file", "source_row_num", "farmer_code", "farmer_code_source"]
    )
    con.register("_farmer_bridge_df", bridge_df)
    con.execute("CREATE OR REPLACE TEMP TABLE _farmer_code_bridge AS SELECT * FROM _farmer_bridge_df")
    con.unregister("_farmer_bridge_df")


def run_sql_file(con: duckdb.DuckDBPyConnection, filename: str) -> None:
    path = SQL_DIR / filename
    if not path.exists():
        raise FileNotFoundError(f"Missing SQL file: {path}")
    con.execute(path.read_text(encoding="utf-8"))
    print(f"  OK: {filename}")


def verify_and_export_curated(con: duckdb.DuckDBPyConnection, include_marts: bool) -> None:
    tables_to_check = [
        "stg_ledger", "dim_calendar", "dim_chamber", "dim_market",
        "dim_party_buyer", "dim_party_farmer", "fact_opening_stock",
        "fact_public_price", "audit_missing_market_days", "fact_transaction",
    ]
    if include_marts:
        tables_to_check += ["mart_price_gap", "mart_payment_delay", "mart_storage_result", "mart_stock"]

    raw_phones = {
        re.sub(r"\D", "", str(r[0]))
        for r in con.execute("SELECT DISTINCT MOBILE FROM raw_ledger WHERE MOBILE IS NOT NULL").fetchall()
        if len(re.sub(r"\D", "", str(r[0]))) >= 10
    }

    CURATED_DIR.mkdir(parents=True, exist_ok=True)
    for tbl in tables_to_check:
        cols = [r[0] for r in con.execute(f"DESCRIBE {tbl}").fetchall()]
        pii_cols = [c for c in cols if c.lower() in PII_COL_NAMES]
        if pii_cols:
            raise RuntimeError(f"PII CHECK FAILED: {tbl} exposes forbidden column(s): {pii_cols}")
        df = con.execute(f"SELECT * FROM {tbl}").df()
        text_cols = [c for c in df.columns if not pd.api.types.is_numeric_dtype(df[c])]
        if text_cols:
            text_blob = df[text_cols].fillna("").astype(str).to_csv(index=False)
            if PHONE_RE.search(text_blob):
                raise RuntimeError(f"PII CHECK FAILED: 10-digit mobile number pattern detected in text columns of {tbl}")
            for phone in raw_phones:
                if phone in text_blob:
                    raise RuntimeError(f"PII CHECK FAILED: raw MOBILE value leaked into {tbl}")
        df.to_parquet(CURATED_DIR / f"{tbl}.parquet", index=False)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build HarvestIQ clean DuckDB tables & measures.")
    parser.add_argument(
        "--slice-only",
        action="store_true",
        help="Build only SQL 00-05 (respecting D-10 build gate until written approval).",
    )
    args = parser.parse_args()

    PROC_DIR.mkdir(parents=True, exist_ok=True)
    hmac_key = load_hmac_key()
    con = duckdb.connect(str(DB_PATH))

    try:
        load_config_tables(con)
        src_used = ensure_raw_and_disposition(con)
        print(f"Raw ledger source: {src_used}")
        ag_n, os_n = load_optional_external_raw(con)
        print(f"External inputs -> raw_agmarknet: {ag_n} rows | raw_opening_stock: {os_n} rows")

        validate_raw_domains(con)
        build_farmer_code_bridge(con, hmac_key)

        for sql_file in SLICE_SQL_FILES:
            run_sql_file(con, sql_file)

        if not args.slice_only:
            print("NOTE (D-10): Building mart SQL 06-09 locally; hold merging past first slice on main until written approval.")
            for sql_file in MART_SQL_FILES:
                run_sql_file(con, sql_file)

        con.execute("DROP TABLE IF EXISTS _farmer_code_bridge")
        verify_and_export_curated(con, include_marts=not args.slice_only)

        print("\n=== WAREHOUSE ROW COUNTS ===")
        summary_tables = [
            "raw_ledger", "ledger_disposition", "stg_ledger", "fact_transaction",
            "dim_party_farmer", "dim_party_buyer", "dim_chamber", "dim_market",
            "dim_calendar", "fact_opening_stock", "fact_public_price",
        ]
        if not args.slice_only:
            summary_tables += ["mart_price_gap", "mart_payment_delay", "mart_storage_result", "mart_stock"]
        for tbl in summary_tables:
            n = con.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            print(f"  {tbl:<28s} {n:>8,d}")

        if not args.slice_only:
            purch_q, sale_q = con.execute("""
                SELECT
                    ROUND(SUM(CASE WHEN txn_type = 'purchase' THEN qty_qtl ELSE 0 END), 2),
                    ROUND(SUM(CASE WHEN txn_type = 'sale' THEN qty_qtl ELSE 0 END), 2)
                FROM fact_transaction
            """).fetchone()
            uncov_q = con.execute("""
                SELECT ROUND(COALESCE(SUM(sale_qty_allocated_qtl), 0), 2)
                FROM mart_storage_result
                WHERE match_status = 'sales not covered by stock'
            """).fetchone()[0]
            print(f"\n  Purchases: {purch_q:,.1f} Qtl | Sales: {sale_q:,.1f} Qtl | Net diff: {purch_q - sale_q:,.1f} Qtl | Uncovered FIFO Qtl: {uncov_q:,.1f}")
    finally:
        con.close()


if __name__ == "__main__":
    main()
