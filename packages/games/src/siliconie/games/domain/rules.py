"""Games' rules: checking a game's settings and scoring an answer."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from .errors import Rejected


def text(value: Any, name: str, limit: int, *, needed: bool = False) -> str:
    out = " ".join(str(value or "").split())
    if needed and not out:
        raise Rejected(name, "required")
    if len(out) > limit:
        raise Rejected(name, "too_long")
    return out


def number(value: Any, name: str, low: int, high: int) -> int:
    try:
        out = int(value)
    except (TypeError, ValueError):
        raise Rejected(name, "invalid") from None
    if out < low or out > high:
        raise Rejected(name, "out_of_range")
    return out


def score(points: int, share: Decimal, *, seconds: int, used: float, bonus: bool) -> int:
    """What an answer scores: ``share`` of the points (1 when right), and where the game gives one, a bonus of up
    to half the points for answering fast."""
    if share <= 0:
        return 0
    base = Decimal(points) * share
    extra = Decimal(0)
    if bonus and seconds > 0:
        left = max(Decimal(0), Decimal(seconds) - Decimal(str(used))) / Decimal(seconds)
        extra = Decimal(points) * share * left / 2
    return int((base + extra).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def ranked(runs: list[Any]) -> list[Any]:
    """Each person's best run: the highest score, then most right, then the quickest."""
    best: dict[Any, Any] = {}
    for r in runs:
        key = (-r.score, -r.correct, r.seconds_taken)
        if r.person_id not in best or key < best[r.person_id][0]:
            best[r.person_id] = (key, r)
    return [r for _, r in sorted(best.values(), key=lambda x: x[0])]
