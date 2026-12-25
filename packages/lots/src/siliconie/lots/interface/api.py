"""For other packages (assays, sales): a place's lot, and recording what happened to it."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from ..application import keeping
from ..domain.errors import Refused, Rejected
from ..application.ports import store


class Unavailable(Exception):
    """The lot can't take that: used up, recalled, or not that much in it."""


def lot(place: UUID, key: UUID) -> dict[str, Any] | None:
    x = store().lots.get(key)
    if x is None or x.container_id != place:
        return None
    return {"id": x.id, "code": x.code, "product": x.product, "quantity": x.quantity, "unit": x.unit,
            "status": x.status, "origin": x.origin}


def record(ctx: Context, key: UUID, kind: str, data: dict[str, Any], note: str = "") -> None:
    """Add to a lot's history in the caller's place, such as "tested" with a lab's results."""
    try:
        keeping.record(ctx, key, kind, {"data": data, "note": note})
    except (Refused, Rejected) as exc:
        raise Unavailable(str(exc)) from None


def take(ctx: Context, key: UUID, kind: str, quantity: Any, data: dict[str, Any], note: str = "") -> None:
    """Take quantity out of a lot in the caller's place ("sold" or "used"), recorded in its history."""
    try:
        keeping.record(ctx, key, kind, {"data": data, "note": note, "quantity": quantity})
    except (Refused, Rejected) as exc:
        raise Unavailable(str(exc)) from None
