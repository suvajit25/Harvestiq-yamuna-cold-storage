import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import load_raw


def test_twelve_files_and_total_rows():
    ledger, log = load_raw.load_all()
    assert ledger.height == load_raw.EXPECTED_ROWS
    assert ledger["file_month"].n_unique() == 12
    assert log.height == 12


def test_row_ids_are_unique():
    ledger, _ = load_raw.load_all()
    assert ledger["row_id"].n_unique() == ledger.height


def test_every_month_reconciles_with_zero_difference():
    _, log = load_raw.load_all()
    assert (log["rows_loaded"] + log["rows_set_aside"] == log["rows_in_file"]).all()
    assert (log["difference"] == 0).all()


def test_raw_files_unchanged_by_loading():
    _, log = load_raw.load_all()
    assert log["checksum_match"].all()
