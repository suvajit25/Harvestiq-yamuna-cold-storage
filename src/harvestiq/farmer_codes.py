"""Replace farmer identifiers with codes.

Rule F1: a farmer who already has a ledger code (F1000 to F1419) keeps it.
Rule F2: a line with a blank code is given the existing code only when its name AND mobile
         match exactly one existing code. Names alone are not enough: 181 names cover 413 codes.
Rule F3: otherwise the line gets a generated code F9001, F9002, ... One generated code per
         distinct (name, mobile) pair, numbered in order of first appearance (date, then TXN_NO).
         The numbering depends only on the input files, so every run gives the same codes.
Names, mobile numbers and villages never leave this module: the result holds the code only.
"""
from __future__ import annotations

import pandas as pd

GENERATED_PREFIX = "F9"


def _key(name: pd.Series, mobile: pd.Series) -> pd.Series:
    return name.fillna("").str.strip().str.casefold() + "|" + mobile.fillna("").str.strip()


def assign_farmer_codes(df: pd.DataFrame) -> pd.Series:
    """Return one farmer code per row of `df`.

    `df` needs the columns PARTY_CODE, PARTY_NAME, MOBILE, TXN_DATE_PARSED and TXN_NO,
    and holds farmer (purchase) lines only.
    """
    df = df.copy()
    df["_key"] = _key(df["PARTY_NAME"], df["MOBILE"])
    has_code = df["PARTY_CODE"].fillna("").str.strip() != ""
    has_mobile = df["MOBILE"].fillna("").str.strip() != ""

    known = df[has_code & has_mobile].groupby("_key")["PARTY_CODE"].agg(lambda s: set(s))
    unique_known = {k: next(iter(v)) for k, v in known.items() if len(v) == 1}

    codes = df["PARTY_CODE"].fillna("").str.strip().copy()
    blank = ~has_code
    matched = df.loc[blank & has_mobile, "_key"].map(unique_known)
    codes.loc[matched.index] = matched.fillna("")

    still_blank = codes == ""
    order = df[still_blank].sort_values(["TXN_DATE_PARSED", "TXN_NO"])
    generated: dict[str, str] = {}
    for key in order["_key"]:
        if key not in generated:
            generated[key] = f"{GENERATED_PREFIX}{len(generated) + 1:03d}"
    codes.loc[still_blank] = df.loc[still_blank, "_key"].map(generated)
    return codes
