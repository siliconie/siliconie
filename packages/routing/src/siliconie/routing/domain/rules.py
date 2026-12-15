"""Routing's rules: stops, their order, distance, and how a stop moves on."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from . import entities as e
from .errors import Rejected

MAX_STOPS = 100

Point = tuple[float, float]


def text(value: Any, field: str, limit: int, *, required: bool = False) -> str:
    found = " ".join(str(value or "").split())
    if required and not found:
        raise Rejected(field, "required")
    if len(found) > limit:
        raise Rejected(field, "too_long")
    return found


def kind(value: Any) -> str:
    if value not in e.KINDS:
        raise Rejected("kind", "invalid_stop_kind")
    return value


def subject_ids(values: Any) -> list[str]:
    if values in (None, ""):
        return []
    if not isinstance(values, list) or len(values) > 200:
        raise Rejected("subject_ids", "invalid")
    found = [text(v, "subject_ids", 80) for v in values]
    return list(dict.fromkeys(v for v in found if v))


def progress(status: str, to: str) -> str:
    """A pending stop is arrived at, then done; or skipped. A settled stop stays settled."""
    if to not in (e.ARRIVED, e.DONE, e.SKIPPED):
        raise Rejected("status", "invalid_stop_status")
    if status in e.SETTLED or (to == e.ARRIVED and status == e.ARRIVED):
        return status
    return to


def ordered(stops: list[e.Stop], where: Callable[[e.Stop], Point | None],
            distance: Callable[[Point, Point], float]) -> list[e.Stop]:
    """Pick-ups first, as given; then the rest, each the nearest to the stop before it. Stops with no point keep
    their order at the end."""
    pickups = [s for s in stops if s.kind == e.PICKUP]
    rest = [s for s in stops if s.kind != e.PICKUP and where(s) is not None]
    unknown = [s for s in stops if s.kind != e.PICKUP and where(s) is None]
    found = list(pickups)
    here = next((where(s) for s in reversed(pickups) if where(s) is not None), None)
    while rest:
        nearest = min(rest, key=lambda s: distance(here, where(s))) if here is not None else rest[0]
        rest.remove(nearest)
        found.append(nearest)
        here = where(nearest)
    return found + unknown


def length(stops: list[e.Stop], where: Callable[[e.Stop], Point | None],
           distance: Callable[[Point, Point], float]) -> float | None:
    """Kilometres between the stops that have points, in order; None when fewer than two have one."""
    points = [p for p in map(where, stops) if p is not None]
    if len(points) < 2:
        return None
    return round(sum(distance(a, b) for a, b in zip(points, points[1:])), 2)
