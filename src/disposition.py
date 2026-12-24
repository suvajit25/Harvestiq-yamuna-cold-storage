from pathlib import Path
import re
import duckdb
import pandas as pd

RAW_DIR = Path("data/raw")
PROC_DIR = Path("data/processed")
DB_PATH = PROC_DIR / "harvestiq.duckdb"

DATA_COLS = [
    "TXN_NO", "TXN_DATE", "TYPE", "PARTY_CODE", "PARTY_NAME", "MOBILE",
    "VILLAGE", "VARIETY", "GRADE", "QTY", "UNIT", "RATE", "AMOUNT",
    "MARKET", "PAY_DATE", "REMARKS", "CHAMBER", "BAGS",
]
PURCHASE_TYPES = {"Kharid", "Purchase", "PUR"}
TEST_NAMES = {"test", "demo", "test entry"}
DATE_FORMATS = ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%y", "%d-%b-%y")

STATUS_COUNT_SQL = """
SELECT
    COALESCE(NULLIF(TRIM(status), ''), '(blank)') AS status_label,
    COUNT(*) AS row_count
FROM raw_ledger
GROUP BY 1
ORDER BY
    CASE COALESCE(NULLIF(TRIM(status), ''), '(blank)')
        WHEN '(blank)' THEN 0
        WHEN 'loaded' THEN 1
        WHEN 'loaded with correction' THEN 2
        WHEN 'set aside' THEN 3
        ELSE 4
    END;
"""


def parse_strict_date(value: str):
    s = value.strip()
    if not s:
        return None
    for fmt in DATE_FORMATS:
        try:
            return pd.to_datetime(s, format=fmt)
        except ValueError:
            continue
    return "INVALID"


def load_raw_with_blank_status(raw_dir: Path = RAW_DIR) -> pd.DataFrame:
    files = sorted(raw_dir.glob("YCS_ledger_*.csv"))
    if len(files) != 12:
        raise ValueError(f"Expected 12 YCS_ledger_*.csv files in {raw_dir}, found {len(files)}")

    frames = []
    for f in files:
        df = pd.read_csv(f, dtype=str, keep_default_na=False)
        if list(df.columns) != DATA_COLS:
            raise ValueError(f"Unexpected header in {f.name}: {list(df.columns)}")
        df["source_file"] = f.name
        df["source_row_num"] = range(1, len(df) + 1)
        df["status"] = ""  # Default value: blank before labelling
        frames.append(df)

    return pd.concat(frames, ignore_index=True)


def assign_dispositions(raw: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    df = raw.copy()

    # Rule 1: Exact duplicate across all 18 raw columns (first copy kept)
    first_seen = {}
    is_dup, dup_of = [], []
    for _, r in df.iterrows():
        key = tuple(r[c] for c in DATA_COLS)
        if key in first_seen:
            is_dup.append(True)
            dup_of.append(first_seen[key])
        else:
            first_seen[key] = f"{r['source_file']}:row_{r['source_row_num']}"
            is_dup.append(False)
            dup_of.append("")
    df["is_dup"] = is_dup
    df["dup_of"] = dup_of

    # Rule 2: Test / demo entries (after exact duplicates)
    party_lower = df["PARTY_NAME"].str.strip().str.lower()
    qty_num = pd.to_numeric(df["QTY"], errors="coerce")
    df["is_test_after_dup"] = (~df["is_dup"]) & party_lower.isin(TEST_NAMES) & (qty_num == 1)

    # Index loaded genuine rows by TXN_NO for written reason references
    real_ref_map = {}
    for _, r in df.loc[~(df["is_dup"] | df["is_test_after_dup"])].iterrows():
        real_ref_map.setdefault(
            r["TXN_NO"], f"{r['source_file']}:row_{r['source_row_num']}"
        )

    # Rule 3: Corrections aligned with docs/design.md Sec. 6 & decision-log.md D-08
    # (blank farmer code 63, impossible PAY_DATE 104, PAY_DATE < TXN_DATE 16; buyers keyed by name)
    txn_dt = df["TXN_DATE"].map(parse_strict_date)
    pay_dt = df["PAY_DATE"].map(parse_strict_date)

    labels, rule_codes, reasons = [], [], []
    for idx, r in df.iterrows():
        if r["is_dup"]:
            labels.append("set aside")
            rule_codes.append("EXACT_DUPLICATE")
            reasons.append(
                f"Exact duplicate across all 18 raw columns; identical to earlier row "
                f"{r['dup_of']} (first copy retained)."
            )
            continue

        if r["is_test_after_dup"]:
            real_ref = real_ref_map.get(r["TXN_NO"], "none")
            labels.append("set aside")
            rule_codes.append("TEST_DEMO_ROW")
            reasons.append(
                f"Test/demo entry: PARTY_NAME='{r['PARTY_NAME'].strip()}' with "
                f"QTY={r['QTY'].strip()} (shares TXN_NO {r['TXN_NO']} with loaded row {real_ref})."
            )
            continue

        corrections = []
        t_val, p_val = txn_dt.iloc[idx], pay_dt.iloc[idx]
        if p_val == "INVALID":
            corrections.append(f"impossible PAY_DATE '{r['PAY_DATE'].strip()}' blanked to NULL")
        if r["PARTY_CODE"].strip() == "" and r["TYPE"].strip() in PURCHASE_TYPES:
            corrections.append("blank farmer PARTY_CODE filled from (name, mobile) or new code")
        if isinstance(t_val, pd.Timestamp) and isinstance(p_val, pd.Timestamp) and p_val < t_val:
            corrections.append(
                f"PAY_DATE ({r['PAY_DATE'].strip()}) earlier than TXN_DATE ({r['TXN_DATE'].strip()}) flagged"
            )

        if corrections:
            labels.append("loaded with correction")
            rule_codes.append("CORRECTION_APPLIED")
            reasons.append("; ".join(corrections))
        else:
            labels.append("loaded")
            rule_codes.append("CLEAN_LOADED")
            reasons.append("Passed row checks; standard mapping and unit rules applied downstream.")

    raw_labelled = raw.copy()
    raw_labelled["status"] = labels

    # Non-PII output tables (PARTY_NAME, MOBILE, and VILLAGE excluded)
    disposition_df = pd.DataFrame({
        "source_file": raw["source_file"],
        "source_row_num": raw["source_row_num"].astype(int),
        "txn_no": raw["TXN_NO"],
        "status": labels,
        "rule_code": rule_codes,
        "reason_text": reasons,
    })

    sa_mask = disposition_df["status"] == "set aside"
    set_aside_df = pd.DataFrame({
        "source_file": raw.loc[sa_mask, "source_file"].values,
        "source_row_num": raw.loc[sa_mask, "source_row_num"].astype(int).values,
        "txn_no": raw.loc[sa_mask, "TXN_NO"].values,
        "txn_date_raw": raw.loc[sa_mask, "TXN_DATE"].values,
        "txn_type_raw": raw.loc[sa_mask, "TYPE"].values,
        "qty_raw": raw.loc[sa_mask, "QTY"].values,
        "unit_raw": raw.loc[sa_mask, "UNIT"].values,
        "rate_raw": raw.loc[sa_mask, "RATE"].values,
        "amount_raw": raw.loc[sa_mask, "AMOUNT"].values,
        "rule_code": disposition_df.loc[sa_mask, "rule_code"].values,
        "reason_text": disposition_df.loc[sa_mask, "reason_text"].values,
    })

    phone_re = re.compile(r"\b[6-9]\d{9}\b")
    for name, tbl in [("ledger_disposition", disposition_df), ("set_aside_rows", set_aside_df)]:
        if phone_re.search(tbl.to_csv(index=False)):
            raise RuntimeError(f"PII check failed: 10-digit mobile number detected in {name}")

    return raw_labelled, disposition_df, set_aside_df


def run() -> None:
    PROC_DIR.mkdir(parents=True, exist_ok=True)
    raw_blank = load_raw_with_blank_status()

    con = duckdb.connect(str(DB_PATH))
    con.register("raw_blank_view", raw_blank)
    con.execute("CREATE OR REPLACE TABLE raw_ledger AS SELECT * FROM raw_blank_view")

    # Start here check: count rows per status while all rows are still blank
    print("=== BEFORE LABELLING (default blank status) ===")
    print(con.execute(STATUS_COUNT_SQL).df().to_string(index=False))

    raw_labelled, disposition_df, set_aside_df = assign_dispositions(raw_blank)
    con.register("raw_labelled_view", raw_labelled)
    con.register("disp_view", disposition_df)
    con.register("sa_view", set_aside_df)

    con.execute("""
        UPDATE raw_ledger AS r
        SET status = l.status
        FROM raw_labelled_view AS l
        WHERE r.source_file = l.source_file
          AND r.source_row_num = l.source_row_num
    """)
    con.execute("CREATE OR REPLACE TABLE ledger_disposition AS SELECT * FROM disp_view")
    con.execute("CREATE OR REPLACE TABLE set_aside_rows AS SELECT * FROM sa_view")

    disposition_df.to_parquet(PROC_DIR / "ledger_disposition.parquet", index=False)
    set_aside_df.to_parquet(PROC_DIR / "set_aside_rows.parquet", index=False)

    print("\n=== AFTER LABELLING ===")
    print(con.execute(STATUS_COUNT_SQL).df().to_string(index=False))

    raw_n, blank_n, labelled_n, gap = con.execute("""
        SELECT
            COUNT(*),
            COALESCE(SUM(CASE WHEN status IS NULL OR TRIM(status) = '' THEN 1 ELSE 0 END), 0),
            COALESCE(SUM(CASE WHEN status IN ('loaded', 'loaded with correction', 'set aside') THEN 1 ELSE 0 END), 0),
            COUNT(*) - COALESCE(SUM(CASE WHEN status IN ('loaded', 'loaded with correction', 'set aside') THEN 1 ELSE 0 END), 0)
        FROM raw_ledger
    """).fetchone()
    missing_reasons = con.execute("""
        SELECT COUNT(*) FROM set_aside_rows WHERE reason_text IS NULL OR TRIM(reason_text) = ''
    """).fetchone()[0]
    con.close()

    if blank_n != 0 or raw_n != labelled_n or gap != 0 or missing_reasons != 0:
        raise RuntimeError(
            f"Reconciliation failed: raw={raw_n}, blank={blank_n}, labelled={labelled_n}, "
            f"gap={gap}, missing_reasons={missing_reasons}"
        )

    print(f"\nOK: {labelled_n}/{raw_n} rows labelled, blank={blank_n}, gap={gap}, missing_reasons={missing_reasons}")


if __name__ == "__main__":
    run()
