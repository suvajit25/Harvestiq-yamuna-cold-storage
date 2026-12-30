import csv
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from check_no_personal_data import scan  # noqa: E402
from harvestiq.safe_logging import install  # noqa: E402

HEADER = ["TXN_NO", "TYPE", "PARTY_CODE", "PARTY_NAME", "MOBILE", "VILLAGE"]


def make_raw(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    with (raw / "ledger.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(HEADER)
        w.writerow(["YC1", "Purchase", "F1010", "Ramesh Kumarwal", "9123456780", "Examplepur"])
    return raw


def test_clean_output_passes(tmp_path):
    raw = make_raw(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    (out / "clean.csv").write_text("txn_no,farmer_code\nYC1,F1010\n")
    assert scan(raw, [out]) == []


def test_name_mobile_and_village_are_found_without_printing_them(tmp_path):
    raw = make_raw(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    (out / "run.log").write_text("ok\nloaded ramesh kumarwal\ncall 9123456780\nvillage Examplepur\n")
    kinds = sorted(kind for _, _, kind in scan(raw, [out]))
    assert kinds == ["farmer name", "mobile number", "village"]


def test_the_raw_folder_is_not_searched(tmp_path):
    raw = make_raw(tmp_path)
    assert scan(raw, [tmp_path]) == []


def test_log_filter_masks_mobile_and_name(caplog):
    log = logging.getLogger("pii-test")
    install(log, {"Ramesh Kumarwal"})
    with caplog.at_level(logging.INFO, logger="pii-test"):
        log.info("row for Ramesh Kumarwal mobile 9123456780 failed check")
    assert "Ramesh" not in caplog.text and "9123456780" not in caplog.text
    assert "[name]" in caplog.text and "[mobile]" in caplog.text
