"""Marking rules: questions, marks, and what needs a person to look at it. Question numbers are the exam's own
("1", "2(b)", "IV"), matched exactly, never guessed."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from .entities import INVALID, LOW_CONFIDENCE, MOST_QUESTIONS
from .errors import Rejected


def text(value: Any, name: str, limit: int, *, needed: bool = False) -> str:
    out = " ".join(str(value or "").split())
    if needed and not out:
        raise Rejected(name, "required")
    if len(out) > limit:
        raise Rejected(name, "too_long")
    return out


def amount(value: Any, name: str) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise Rejected(name, "invalid_script_mark")
    try:
        out = Decimal(str(value)).normalize()
    except (InvalidOperation, ValueError):
        raise Rejected(name, "invalid_script_mark") from None
    if not out.is_finite() or out < 0 or out > 10000:
        raise Rejected(name, "invalid_script_mark")
    return out


def num(d: Decimal) -> str:
    return format(d.normalize(), "f")


def _keywords(criterion: dict) -> list[str]:
    given = criterion.get("keywords") or []
    if not isinstance(given, list) or len(given) > 30:
        raise Rejected("questions", "invalid_exam_questions")
    return [k for k in (text(x, "questions", 80) for x in given) if k]


def proposed(asked: list[dict], given: Any) -> list[dict]:
    """A marker's marks as a proposal, one for each question. A mark it can't have given (none, or above the most) is
    left for the person."""
    by_no = {str(m.get("no") or ""): m for m in given or [] if isinstance(m, dict)}
    out = []
    for q in asked:
        m = by_no.get(q["no"]) or {}
        try:
            mark = amount(m.get("mark"), "marks") if m.get("mark") not in (None, "") else None
        except Rejected:
            mark = None
        if mark is not None and mark > Decimal(q["most"]):
            mark = None
        try:
            sure = confidence(m.get("confidence"))
        except Rejected:
            sure = None
        out.append({"no": q["no"], "most": q["most"], "mark": num(mark) if mark is not None else None,
                    "answer": str(m.get("answer") or "")[:3000], "why": str(m.get("why") or "")[:1000],
                    "confidence": sure})
    return out


def questions(value: Any) -> list[dict]:
    if not isinstance(value, list) or not value or len(value) > MOST_QUESTIONS:
        raise Rejected("questions", "invalid_exam_questions")
    out, seen = [], set()
    for x in value:
        if not isinstance(x, dict):
            raise Rejected("questions", "invalid_exam_questions")
        no = str(x.get("no") or "").strip()
        if not no or len(no) > 20 or no in seen:
            raise Rejected("questions", "invalid_exam_questions")
        seen.add(no)
        most = amount(x.get("most"), "questions")
        if most <= 0:
            raise Rejected("questions", "invalid_exam_questions")
        criteria = x.get("criteria") or []
        if not isinstance(criteria, list) or len(criteria) > 30:
            raise Rejected("questions", "invalid_exam_questions")
        out.append({"no": no, "most": num(most),
                    "question": str(x.get("question") or "")[:3000],
                    "criteria": [{"text": text(c.get("text"), "questions", 300, needed=True),
                                  "marks": num(amount(c.get("marks"), "questions")), "keywords": _keywords(c)}
                                 for c in criteria if isinstance(c, dict)],
                    "answer": str(x.get("answer") or "")[:3000], "guidance": str(x.get("guidance") or "")[:3000]})
    return out


def confidence(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        raise Rejected("confidence", "invalid") from None
    if not 0 <= out <= 1:
        raise Rejected("confidence", "invalid")
    return out


def doubts(marks: list[dict], total_read: str | None, total_confidence: float | None, number_known: bool,
           number_confidence: float | None, floor: float) -> list[tuple[str, str]]:
    """What a person must look at, as (field, reason)."""
    out: list[tuple[str, str]] = []
    if not number_known:
        out.append(("exam_number", INVALID))
    elif number_confidence is not None and number_confidence < floor:
        out.append(("exam_number", LOW_CONFIDENCE))
    for m in marks:
        if m["mark"] is None or Decimal(m["mark"]) > Decimal(m["most"]):
            out.append((f"question:{m['no']}", INVALID))
        elif m["confidence"] is not None and m["confidence"] < floor:
            out.append((f"question:{m['no']}", LOW_CONFIDENCE))
    if total_read is not None:
        given = sum((Decimal(m["mark"]) for m in marks if m["mark"] is not None), Decimal("0"))
        if Decimal(total_read) != given:
            out.append(("total", INVALID))
        elif total_confidence is not None and total_confidence < floor:
            out.append(("total", LOW_CONFIDENCE))
    return out
