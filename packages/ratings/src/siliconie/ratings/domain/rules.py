"""Checking ratings and adding them up, free of storage."""
from __future__ import annotations

from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from . import entities as e
from .errors import Rejected


def score(value: Any, field: str = "score") -> int:
    try:
        out = int(str(value))
    except (TypeError, ValueError):
        raise Rejected(field, "invalid_stars") from None
    if not e.LOWEST <= out <= e.HIGHEST:
        raise Rejected(field, "invalid_stars")
    return out


def criteria(value: Any) -> dict[str, int]:
    if value in (None, ""):
        return {}
    if not isinstance(value, dict) or len(value) > e.MOST_CRITERIA:
        raise Rejected("criteria", "invalid_rating_criteria")
    out = {}
    for k, v in value.items():
        name = str(k).strip()
        if not name or len(name) > 40:
            raise Rejected("criteria", "invalid_rating_criteria")
        out[name] = score(v, "criteria")
    return out


def text(value: Any, field: str = "text", most: int = 2000) -> str:
    out = str(value or "").strip()
    if len(out) > most:
        raise Rejected(field, "rating_text_too_long")
    return out


def stats(ratings: Iterable[e.Rating]) -> dict[str, Any]:
    shown = [r for r in ratings if not r.hidden]
    stars = [0] * e.HIGHEST
    sums: dict[str, list[int]] = {}
    for r in shown:
        stars[r.score - 1] += 1
        for k, v in r.criteria.items():
            sums.setdefault(k, []).append(v)
    one = Decimal("0.1")

    def avg(xs: list[int]) -> Decimal:
        return (Decimal(sum(xs)) / len(xs)).quantize(one, rounding=ROUND_HALF_UP) if xs else Decimal("0.0")

    return {"count": len(shown), "average": avg([r.score for r in shown]), "stars": stars,
            "criteria": {k: avg(v) for k, v in sorted(sums.items())},
            "with_words": sum(1 for r in shown if r.text)}
