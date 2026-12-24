"""Gradebook's rules: marks, scales, and working out results."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from .errors import Rejected

HUNDRED = Decimal(100)


def text(value: Any, field: str, most: int, *, needed: bool = False) -> str:
    said = " ".join(str(value or "").split())
    if needed and not said:
        raise Rejected(field, "required")
    if len(said) > most:
        raise Rejected(field, "too_long")
    return said


def amount(value: Any, field: str, low: Decimal, high: Decimal) -> Decimal:
    try:
        found = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise Rejected(field, "invalid") from None
    if not found.is_finite() or not low <= found <= high:
        raise Rejected(field, "out_of_range")
    return found.quantize(Decimal("0.01"))


def bands(raw: Any) -> list[dict[str, str]]:
    """From the top grade down; each starts at a percentage lower than the one above, and the last starts at 0."""
    if not isinstance(raw, list) or not 2 <= len(raw) <= 20:
        raise Rejected("bands", "invalid_grading_scale")
    out, above = [], HUNDRED + 1
    for b in raw:
        if not isinstance(b, dict):
            raise Rejected("bands", "invalid_grading_scale")
        start = amount(b.get("from"), "bands", Decimal(0), HUNDRED)
        grade = text(b.get("grade"), "bands", 5, needed=True)
        if start >= above:
            raise Rejected("bands", "scale_out_of_order")
        points = amount(b["points"], "bands", Decimal(0), Decimal(100)) if b.get("points") not in (None, "") else None
        out.append({"from": str(start), "grade": grade, "points": "" if points is None else str(points),
                    "remark": text(b.get("remark"), "bands", 40)})
        above = start
    if Decimal(out[-1]["from"]) != 0:
        raise Rejected("bands", "scale_must_reach_zero")
    return out


def graded(percent: Decimal | None, scale: list[dict[str, str]]) -> dict[str, Any]:
    if percent is None or not scale:
        return {"grade": "", "points": None, "remark": ""}
    for b in scale:
        if percent >= Decimal(b["from"]):
            return {"grade": b["grade"], "points": Decimal(b["points"]) if b["points"] else None,
                    "remark": b["remark"]}
    return {"grade": scale[-1]["grade"], "points": None, "remark": scale[-1]["remark"]}


def percent(parts: list[tuple[Decimal, Decimal, Decimal]]) -> Decimal | None:
    """The weighted percentage of (marks, out_of, weight) parts, or none with nothing sat."""
    total = sum((w for _, _, w in parts), Decimal(0))
    if not parts or total <= 0:
        return None
    got = sum((m / o * w for m, o, w in parts), Decimal(0))
    return (got / total * HUNDRED).quantize(Decimal("0.1"))


def ranked(values: dict[Any, Decimal | None]) -> dict[Any, int | None]:
    """Places from the top, ties sharing a place (1, 2, 2, 4)."""
    order = sorted((v for v in values.values() if v is not None), reverse=True)
    return {k: order.index(v) + 1 if v is not None else None for k, v in values.items()}
