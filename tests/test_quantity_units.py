from pathlib import Path

import duckdb
import pytest

SQL = (Path(__file__).parents[1] / "sql" / "10_quantity_to_quintal.sql").read_text()


def con():
    c = duckdb.connect()
    c.execute(SQL.split("CREATE OR REPLACE VIEW")[0])  # the macro only
    return c


@pytest.mark.parametrize(
    "qty,unit,expected",
    [(300, "Qtl", 300), (300, "Bags", 150), (15000, "Kg", 150), (300, " bags ", 150), (1, "KG", 0.01)],
)
def test_conversion(qty, unit, expected):
    got = con().execute("SELECT qty_to_qtl(?, ?)", [qty, unit]).fetchone()[0]
    assert got == pytest.approx(expected)


def test_unknown_unit_stops_the_run():
    with pytest.raises(duckdb.Error, match="Unknown quantity unit: Tonne"):
        con().execute("SELECT qty_to_qtl(5, 'Tonne')").fetchone()


def test_clean_view_has_only_a_quintal_quantity_column():
    c = duckdb.connect()
    c.execute("CREATE TABLE raw_ledger AS SELECT 'YC1' AS txn_no, '300' AS qty, 'Bags' AS unit, '300' AS bags")
    c.execute(SQL)
    cols = [d[0] for d in c.execute("SELECT * FROM stg_ledger_quantity").description]
    assert cols == ["txn_no", "qty_qtl"]
    assert c.execute("SELECT qty_qtl FROM stg_ledger_quantity").fetchone()[0] == 150
