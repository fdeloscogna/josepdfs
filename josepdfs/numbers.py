"""Robust number parsing for extractors.

A recurring hazard when pulling a count out of free text with a regex like
``(\\d[\\d.\\s]*)\\s*WIDGETS`` is that the digit class silently *bridges* a
preceding number and punctuation into the value — e.g. ``"max 106. 1652 WIDGETS"``
becomes ``61652`` instead of ``1652``. This module gives you a number token that
is **contiguous**: it accepts thousands separators only in proper 3-digit groups
(``1.652``, ``1 652``, ``1'652``) or a plain run of digits, and never glues
across a separator into an adjacent number.

Use ``NUMBER`` inside your own patterns, or the helpers below.
"""
from __future__ import annotations

import re
from typing import Optional

# A contiguous number: grouped thousands (1-3 digits then one-or-more groups of
# exactly 3), OR a plain digit run. Optional decimals.
NUMBER = r"(?:\d{1,3}(?:[.\s'’]\d{3})+|\d+)(?:[.,]\d+)?"
_NUMBER_RE = re.compile(NUMBER)
_SEP = re.compile(r"[\s'’]")


_GROUPED = re.compile(r"\d{1,3}(?:[.\s'’]\d{3})+")


def clean_number(token: str) -> Optional[float]:
    """Turn a matched number token into a float, resolving thousands separators.
    A token that is a pure grouped-thousands number ('1.652', '1 652', '1'652')
    is read as an integer (1652); otherwise '.'/',' are treated as a decimal
    point. Returns None if it isn't parseable."""
    if token is None:
        return None
    t = str(token).strip()
    if _GROUPED.fullmatch(t):                      # 1.652 / 1 652 -> 1652
        return float(re.sub(r"[.\s'’]", "", t))
    t = _SEP.sub("", t).replace(",", ".")          # else: comma = decimal point
    try:
        return float(t)
    except ValueError:
        return None


def to_int(token: str) -> Optional[int]:
    v = clean_number(token)
    return int(v) if v is not None and v == int(v) else (None if v is None else int(v))


def number_before(text: str, keyword: str, window: int = 0) -> Optional[float]:
    """The contiguous number immediately preceding ``keyword`` (a regex), e.g.
    ``number_before(txt, r"WIDGETS\\b")`` -> 1652 for ``"... 1652 WIDGETS"`` and
    NOT 61652 for ``"total 106. 1652 WIDGETS"``."""
    m = re.search(rf"({NUMBER})\s*(?:{keyword})", text, re.IGNORECASE)
    return clean_number(m.group(1)) if m else None
