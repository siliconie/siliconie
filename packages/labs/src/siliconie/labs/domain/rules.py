"""Checks on what people give, free of storage."""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any

from . import entities as e
from .errors import Rejected


def text(value: Any, name: str, most: int, *, needed: bool = False) -> str:
    out = str(value or "").strip()
    if needed and not out:
        raise Rejected(name, "required")
    if len(out) > most:
        raise Rejected(name, "too_long")
    return out


def code(value: Any) -> str:
    out = text(value, "code", 20, needed=True).upper()
    if not re.match(r"^[A-Z0-9][A-Z0-9_\-]*$", out):
        raise Rejected("code", "invalid_test_code")
    return out


def number(value: Any, name: str) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(Decimal(str(value)))
    except (InvalidOperation, ValueError):
        raise Rejected(name, "not_a_number") from None


def words(value: Any, name: str) -> list[str]:
    out = [str(x).strip().lower() for x in (value or []) if str(x).strip()]
    if len(out) > 20 or any(len(x) > 40 for x in out):
        raise Rejected(name, "too_many")
    return list(dict.fromkeys(out))


def ranges(t: e.Test) -> None:
    if t.kind == e.TEXT:
        if not t.answers:
            raise Rejected("answers", "give_the_answers")
        if any(a not in t.answers for a in t.abnormal):
            raise Rejected("abnormal", "not_an_answer")
        return
    for lo, hi, name in ((t.low, t.high, "high"), (t.critical_low, t.low, "low"), (t.high, t.critical_high,
                                                                                    "critical_high")):
        if lo is not None and hi is not None and lo > hi:
            raise Rejected(name, "range_upside_down")


def flag(item: dict, value: str) -> tuple[str, bool]:
    """The flag for a result (L, H, A for an abnormal answer, or none) and whether it is critical."""
    if item["kind"] == e.TEXT:
        return ("A" if value in item["abnormal"] else ""), False
    n = float(value)
    critical = (item["critical_low"] is not None and n < item["critical_low"]) or (
        item["critical_high"] is not None and n > item["critical_high"])
    if item["low"] is not None and n < item["low"]:
        return "L", critical
    if item["high"] is not None and n > item["high"]:
        return "H", critical
    return "", critical


def result(item: dict, given: Any) -> str:
    if item["kind"] == e.TEXT:
        out = str(given or "").strip().lower()
        if out not in item["answers"]:
            raise Rejected("results", "not_an_answer")
        return out
    n = number(given, "results")
    if n is None:
        raise Rejected("results", "not_a_number")
    return str(n)
