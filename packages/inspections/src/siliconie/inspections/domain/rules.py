"""Checks and sums on checklists and answers, free of storage."""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from . import entities as e
from .errors import Rejected

KEY = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,39}$")


def text(value: Any, name: str, most: int, *, needed: bool = False) -> str:
    out = str(value or "").strip()
    if needed and not out:
        raise Rejected(name, "required")
    if len(out) > most:
        raise Rejected(name, "too_long")
    return out


def items(value: Any) -> list[dict]:
    if not isinstance(value, list) or not 1 <= len(value) <= 200:
        raise Rejected("items", "invalid_checklist_item")
    out, seen = [], set()
    for i, x in enumerate(value, 1):
        if not isinstance(x, dict):
            raise Rejected("items", "invalid_checklist_item")
        key = str(x.get("key") or i).strip().lower()
        if not KEY.match(key) or key in seen:
            raise Rejected("items", "invalid_checklist_item")
        seen.add(key)
        try:
            weight = int(Decimal(str(x.get("weight", 1))))
        except (InvalidOperation, ValueError):
            raise Rejected("items", "invalid_checklist_item") from None
        if not 0 <= weight <= 100:
            raise Rejected("items", "invalid_checklist_item")
        out.append({"key": key, "section": text(x.get("section"), "items", 80),
                    "question": text(x.get("question"), "items", 300, needed=True), "weight": weight,
                    "critical": bool(x.get("critical")), "guidance": text(x.get("guidance"), "items", 500)})
    return out


def pass_mark(value: Any) -> int:
    try:
        n = int(Decimal(str(value)))
    except (InvalidOperation, ValueError):
        raise Rejected("pass_mark", "invalid_pass_mark") from None
    if not 0 <= n <= 100:
        raise Rejected("pass_mark", "invalid_pass_mark")
    return n


def answer(item: dict, given: dict) -> dict:
    a = str(given.get("answer") or "").strip().lower()
    if a not in (e.PASS, e.FAIL, e.NA):
        raise Rejected("answers", "invalid_inspection_answer")
    photos = given.get("photos") or []
    if not isinstance(photos, list) or len(photos) > 10:
        raise Rejected("answers", "invalid_inspection_answer")
    try:
        photos = [str(UUID(str(p))) for p in photos]
    except ValueError:
        raise Rejected("answers", "invalid_inspection_answer") from None
    note = text(given.get("note"), "answers", 1000)
    if a == e.FAIL and not note:
        raise Rejected("answers", "say_what_failed")
    return {**item, "answer": a, "note": note, "photos": photos}


def score(answered: list[dict]) -> tuple[float | None, int]:
    """The weight that passed over the weight that applied, as a percent; and how many critical items failed."""
    applied = sum(x["weight"] for x in answered if x.get("answer") in (e.PASS, e.FAIL))
    passed = sum(x["weight"] for x in answered if x.get("answer") == e.PASS)
    critical = sum(1 for x in answered if x.get("answer") == e.FAIL and x.get("critical"))
    return (round(passed * 100 / applied, 1) if applied else None), critical
