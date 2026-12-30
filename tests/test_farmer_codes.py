import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from harvestiq.farmer_codes import assign_farmer_codes  # noqa: E402


def frame(rows):
    df = pd.DataFrame(rows, columns=["TXN_NO", "TXN_DATE_PARSED", "PARTY_CODE", "PARTY_NAME", "MOBILE"])
    df["TXN_DATE_PARSED"] = pd.to_datetime(df["TXN_DATE_PARSED"])
    return df


def test_existing_code_is_kept():
    df = frame([("A1", "2026-03-01", "F1010", "Name One", "9000000001")])
    assert assign_farmer_codes(df).tolist() == ["F1010"]


def test_blank_code_takes_the_one_matching_code():
    df = frame([
        ("A1", "2026-03-01", "F1010", "Name One", "9000000001"),
        ("A2", "2026-03-02", "", "name one", "9000000001"),
    ])
    assert assign_farmer_codes(df).tolist() == ["F1010", "F1010"]


def test_two_codes_for_the_same_name_and_mobile_is_ambiguous():
    df = frame([
        ("A1", "2026-03-01", "F1010", "Name One", "9000000001"),
        ("A2", "2026-03-01", "F1011", "Name One", "9000000001"),
        ("A3", "2026-03-02", "", "Name One", "9000000001"),
    ])
    assert assign_farmer_codes(df).tolist()[2] == "F9001"


def test_name_alone_is_never_enough():
    df = frame([
        ("A1", "2026-03-01", "F1010", "Name One", "9000000001"),
        ("A2", "2026-03-02", "", "Name One", ""),
    ])
    assert assign_farmer_codes(df).tolist()[1] == "F9001"


def test_generated_codes_are_stable_and_one_per_person():
    rows = [
        ("A2", "2026-03-05", "", "Name Two", "9000000002"),
        ("A1", "2026-03-04", "", "Name Three", ""),
        ("A3", "2026-03-06", "", "Name Two", "9000000002"),
    ]
    first = assign_farmer_codes(frame(rows)).tolist()
    again = assign_farmer_codes(frame(list(reversed(rows)))).tolist()
    assert first == ["F9002", "F9001", "F9002"]
    assert again == list(reversed(first))


def test_output_holds_codes_only():
    df = frame([("A1", "2026-03-01", "", "Name One", "9000000001")])
    out = assign_farmer_codes(df)
    assert out.str.fullmatch(r"F\d{4}|F9\d{3}").all()
