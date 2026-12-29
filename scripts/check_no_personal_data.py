#!/usr/bin/env python3
"""Search for personal data outside the raw files.

Usage: python scripts/check_no_personal_data.py RAW_DIR SEARCH_DIR [SEARCH_DIR ...]

It reads every farmer name, mobile number and village in the raw CSVs, then searches every text
file under the SEARCH_DIRs (logs, outputs, the repository) for them. It prints file and line
number only, never the value found. Exit code 0 = clean, 1 = something found.
Do not pass the raw folder as a SEARCH_DIR.
"""
import csv
import re
import sys
from pathlib import Path

SKIP_SUFFIXES = {".parquet", ".duckdb", ".png", ".jpg", ".pdf", ".zip", ".pyc"}
SKIP_NAMES = {"test", "test entry", "demo"}


def load_terms(raw_dir: Path):
    names, mobiles, villages = set(), set(), set()
    for f in sorted(raw_dir.glob("*.csv")):
        with f.open(newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                code = (row.get("PARTY_CODE") or "").strip()
                kind = (row.get("TYPE") or "").strip().lower()
                is_farmer = code.startswith("F") or kind in {"kharid", "purchase", "pur"}
                if not is_farmer:
                    continue
                name = (row.get("PARTY_NAME") or "").strip()
                if len(name) > 3 and name.casefold() not in SKIP_NAMES:
                    names.add(name)
                mob = (row.get("MOBILE") or "").strip()
                if re.fullmatch(r"\d{10}", mob):
                    mobiles.add(mob)
                vil = (row.get("VILLAGE") or "").strip()
                if vil:
                    villages.add(vil)
    return names, mobiles, villages


def scan(raw_dir: Path, search_dirs: list[Path]) -> list[tuple[str, int, str]]:
    names, mobiles, villages = load_terms(raw_dir)
    name_re = re.compile("|".join(re.escape(n) for n in sorted(names, key=len, reverse=True)), re.I) if names else None
    vil_re = re.compile(r"\b(" + "|".join(re.escape(v) for v in sorted(villages, key=len, reverse=True)) + r")\b", re.I) if villages else None
    mob_re = re.compile(r"(?<!\d)(" + "|".join(sorted(mobiles)) + r")(?!\d)") if mobiles else None
    raw_resolved = raw_dir.resolve()
    hits = []
    for base in search_dirs:
        for path in base.rglob("*"):
            if not path.is_file() or path.suffix in SKIP_SUFFIXES or ".git" in path.parts:
                continue
            if raw_resolved in path.resolve().parents:
                continue
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except (UnicodeDecodeError, OSError):
                continue
            for i, line in enumerate(lines, 1):
                if mob_re and mob_re.search(line):
                    hits.append((str(path), i, "mobile number"))
                if name_re and name_re.search(line):
                    hits.append((str(path), i, "farmer name"))
                if vil_re and vil_re.search(line):
                    hits.append((str(path), i, "village"))
    return hits


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print(__doc__)
        return 2
    hits = scan(Path(argv[1]), [Path(a) for a in argv[2:]])
    for path, line, kind in hits:
        print(f"FOUND {kind}: {path}, line {line}")
    print("personal data found" if hits else "no personal data found")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
