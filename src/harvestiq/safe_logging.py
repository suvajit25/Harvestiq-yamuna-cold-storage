"""Logging that cannot carry personal data.

Rule L1: log messages name the file, line number and rule. They never print a row value.
Rule L2: as a second safety net, install() adds a filter that masks any 10-digit number
         (a mobile number) and any farmer name loaded from the raw files.
"""
from __future__ import annotations

import logging
import re

_MOBILE = re.compile(r"(?<!\d)\d{10}(?!\d)")


class PersonalDataFilter(logging.Filter):
    def __init__(self, names: set[str] | None = None) -> None:
        super().__init__()
        cleaned = sorted({n.strip() for n in (names or set()) if len(n.strip()) > 3}, key=len, reverse=True)
        self._names = re.compile("|".join(re.escape(n) for n in cleaned), re.I) if cleaned else None

    def filter(self, record: logging.LogRecord) -> bool:
        text = record.getMessage()
        text = _MOBILE.sub("[mobile]", text)
        if self._names:
            text = self._names.sub("[name]", text)
        record.msg, record.args = text, ()
        return True


def install(logger: logging.Logger, names: set[str] | None = None) -> None:
    logger.addFilter(PersonalDataFilter(names))
