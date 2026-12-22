"""Appraisals' rules: what questions, answers and plans may be."""
from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

from .entities import QUESTION_KINDS, RATING, Cycle
from .errors import Rejected

KEY = re.compile(r"^[a-z][a-z0-9_]{0,39}$")


def text(value: Any, field: str, most: int, *, needed: bool = False) -> str:
    said = str(value or "").strip()
    if needed and not said:
        raise Rejected(field, "required")
    if len(said) > most:
        raise Rejected(field, "too_long")
    return said


def questions(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list) or not 1 <= len(value) <= 30:
        raise Rejected("questions", "invalid_questions")
    out, keys = [], set()
    for q in value:
        if not isinstance(q, dict) or not KEY.match(str(q.get("key", ""))) or q.get("kind") not in QUESTION_KINDS:
            raise Rejected("questions", "invalid_questions")
        if q["key"] in keys:
            raise Rejected("questions", "invalid_questions")
        keys.add(q["key"])
        out.append({"key": q["key"], "text": text(q.get("text"), "questions", 300, needed=True), "kind": q["kind"]})
    return out


def answers(cycle: Cycle, given: Any, *, complete: bool) -> dict[str, Any]:
    """Answers kept by question; a rating is a whole number from 1 to the cycle's scale. Complete: every rating
    answered."""
    if not isinstance(given, dict):
        raise Rejected("answers", "invalid_answers")
    known = {q["key"]: q for q in cycle.questions}
    out: dict[str, Any] = {}
    for key, value in given.items():
        q = known.get(key)
        if q is None:
            raise Rejected("answers", "invalid_answers")
        if value in (None, ""):
            continue
        if q["kind"] == RATING:
            if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= cycle.scale:
                raise Rejected("answers", "rating_out_of_scale")
            out[key] = value
        else:
            out[key] = text(value, "answers", 4000)
    if complete and any(q["kind"] == RATING and q["key"] not in out for q in cycle.questions):
        raise Rejected("answers", "ratings_missing")
    return out


def rating(cycle: Cycle, given: dict[str, Any]) -> Decimal | None:
    found = [given[q["key"]] for q in cycle.questions if q["kind"] == RATING and q["key"] in given]
    return (Decimal(sum(found)) / len(found)).quantize(Decimal("0.01")) if found else None


def items(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list) or len(value) > 20:
        raise Rejected("items", "invalid_items")
    out = []
    for item in value:
        said = item.get("text") if isinstance(item, dict) else item
        out.append({"text": text(said, "items", 500, needed=True),
                    "done": bool(item.get("done")) if isinstance(item, dict) else False})
    return out
