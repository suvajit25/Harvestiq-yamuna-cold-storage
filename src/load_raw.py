"""Task: load the twelve monthly ledger files exactly as received.

What this script does
1. Reads every CSV as text (nothing is converted or edited).
2. Gives every row a row_id (file month + line number in that file).
3. Counts the rows of each file two ways (csv module and Polars) and they must match.
4. Takes a SHA-256 checksum of each raw file before and after loading. They must match.
5. Writes a load log (logs/load_log.csv) and the raw table (data/staging/ledger_raw.parquet).

Set-aside rows (duplicates, test rows and so on) come in the next task. For now
rows_set_aside is 0, and loaded + set aside must equal the rows in the file.
No names or phone numbers are printed or written to the log.
"""
import csv
import hashlib
import re
from datetime import datetime
from pathlib import Path

import polars as pl

RAW_DIR = Path("data/raw")
OUT_FILE = Path("data/staging/ledger_raw.parquet")
LOG_FILE = Path("logs/load_log.csv")
EXPECTED_FILES = 12      # December 2025 to November 2026
EXPECTED_ROWS = 2481     # BRD section 8


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def count_rows_independently(path: Path) -> int:
    """Count data rows with the csv module (not Polars), header excluded."""
    with open(path, newline="", encoding="utf-8") as f:
        return sum(1 for _ in csv.reader(f)) - 1


def load_all():
    files = sorted(RAW_DIR.glob("*.csv"))
    if len(files) != EXPECTED_FILES:
        raise SystemExit(f"CHECK FAILED: expected {EXPECTED_FILES} files, found {len(files)}")

    frames, log = [], []
    for path in files:
        month = re.search(r"(\d{4}_\d{2})", path.name).group(1)
        checksum_before = sha256_of(path)

        df = pl.read_csv(path, infer_schema=False)           # everything as text
        df = df.with_row_index("n", offset=1).with_columns(
            pl.lit(month).alias("file_month"),
            (pl.lit(month + "-") + pl.col("n").cast(pl.Utf8).str.zfill(4)).alias("row_id"),
        ).drop("n")

        rows_in_file = count_rows_independently(path)
        rows_loaded = df.height
        rows_set_aside = 0                                   # filled in by the next task
        checksum_after = sha256_of(path)

        if rows_in_file != rows_loaded + rows_set_aside:
            raise SystemExit(f"CHECK FAILED: {path.name} has {rows_in_file} rows, "
                             f"loaded {rows_loaded}, set aside {rows_set_aside}")
        if checksum_before != checksum_after:
            raise SystemExit(f"CHECK FAILED: {path.name} changed while loading")

        log.append({
            "file": path.name,
            "rows_in_file": rows_in_file,
            "rows_loaded": rows_loaded,
            "rows_set_aside": rows_set_aside,
            "difference": rows_in_file - rows_loaded - rows_set_aside,
            "sha256_before": checksum_before,
            "sha256_after": checksum_after,
            "checksum_match": checksum_before == checksum_after,
        })
        frames.append(df)

    ledger = pl.concat(frames, how="vertical")               # same columns in every file
    if ledger.height != EXPECTED_ROWS:
        raise SystemExit(f"CHECK FAILED: total rows {ledger.height}, expected {EXPECTED_ROWS}")
    return ledger, pl.DataFrame(log)


def main():
    ledger, log = load_all()
    run_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log = log.with_columns(pl.lit(run_time).alias("run_time"))

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    ledger.write_parquet(OUT_FILE)
    log.write_csv(LOG_FILE)

    print(f"{'file':<26}{'in file':>9}{'loaded':>8}{'aside':>7}{'diff':>6}  checksum")
    for r in log.iter_rows(named=True):
        ok = "match" if r["checksum_match"] else "CHANGED"
        print(f"{r['file']:<26}{r['rows_in_file']:>9}{r['rows_loaded']:>8}"
              f"{r['rows_set_aside']:>7}{r['difference']:>6}  {ok}")
    print(f"{'TOTAL':<26}{log['rows_in_file'].sum():>9}{log['rows_loaded'].sum():>8}"
          f"{log['rows_set_aside'].sum():>7}{log['difference'].sum():>6}")
    print(f"\nSaved {ledger.height} rows to {OUT_FILE}")
    print(f"Saved load log to {LOG_FILE}")


if __name__ == "__main__":
    main()
