"""Leagues' rules: checking values, the match table, and fixing places."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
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


def money(value: Any, name: str) -> Decimal:
    try:
        out = Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise Rejected(name, "invalid") from None
    if out < 0 or out > Decimal("100000000"):
        raise Rejected(name, "out_of_range")
    return out


def prizes(value: Any, max_prizes: int) -> list[dict[str, Any]]:
    if not isinstance(value, list) or len(value) > max_prizes:
        raise Rejected("prizes", "invalid")
    out, seen = [], set()
    for p in value:
        if not isinstance(p, dict):
            raise Rejected("prizes", "invalid")
        place = number(p.get("place"), "prizes", 1, 1000)
        if place in seen:
            raise Rejected("prizes", "prize_place_twice")
        seen.add(place)
        out.append({"place": place, "title": text(p.get("title"), "prizes", 120, needed=True),
                    "xp": number(p.get("xp") or 0, "prizes", 0, 100000)})
    return sorted(out, key=lambda p: p["place"])


def table(entries: list[Any], matches: list[Any], win: int, draw: int) -> list[dict[str, Any]]:
    """The match table: played, won, drawn, lost, goals for and against, points; ordered by points, then goal
    difference, then goals scored, then name."""
    rows = {x.id: {"entry": x.id, "name": x.name, "person": x.person_id, "played": 0, "won": 0, "drawn": 0,
                   "lost": 0, "for": 0, "against": 0} for x in entries}
    for mt in matches:
        if mt.home_score is None or mt.away_score is None or mt.home_id not in rows or mt.away_id not in rows:
            continue
        for me, mine, theirs in ((mt.home_id, mt.home_score, mt.away_score), (mt.away_id, mt.away_score,
                                                                              mt.home_score)):
            r = rows[me]
            r["played"] += 1
            r["for"] += mine
            r["against"] += theirs
            r["won" if mine > theirs else "lost" if mine < theirs else "drawn"] += 1
    out = list(rows.values())
    for r in out:
        r["difference"] = r["for"] - r["against"]
        r["points"] = r["won"] * win + r["drawn"] * draw
        r["key"] = (-r["points"], -r["difference"], -r["for"])
    out.sort(key=lambda r: (r["key"], r["name"].lower()))
    return placed(out)


def placed(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Give each row its place; rows with the same ``key`` share it."""
    last, place = None, 0
    for i, r in enumerate(rows):
        if r["key"] != last:
            place, last = i + 1, r["key"]
        r["place"] = place
        r.pop("key")
    return rows
