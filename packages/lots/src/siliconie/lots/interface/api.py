"""For other packages (assays, sales): a place's lot, and recording what happened to it."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from ..application import keeping
from ..application.ports import store


def lot(place: UUID, key: UUID) -> dict[str, Any] | None:
    x = store().lots.get(key)
    if x is None or x.container_id != place:
        return None
    return {"id": x.id, "code": x.code, "product": x.product, "quantity": x.quantity, "unit": x.unit,
            "status": x.status, "origin": x.origin}


def record(ctx: Context, key: UUID, kind: str, data: dict[str, Any], note: str = "") -> None:
    """Add to a lot's history in the caller's place, such as "tested" with a lab's results."""
    keeping.record(ctx, key, kind, {"data": data, "note": note})
