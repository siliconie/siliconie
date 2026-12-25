"""What anyone may read, signed in or not: a public lot's story, traced back through what went into it."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from siliconie.kernel import Context, Limit, NotFound, query
from siliconie.kernel.isolation import system_context

from ..application import keeping
from ..application.ports import store
from ..domain import entities as e
from ..domain import rules

VIEW = "lots.view"
LIMITS = (Limit(300, 60, per="address"),)
SHOWN = ("created", "moved", "stored", "tested", "graded", "packed", "split", "combined", "recalled")


def story(x: e.Lot) -> dict[str, Any]:
    history = store().events.of(x.id)
    return {"code": x.code, "product": x.product, "origin": x.origin, "region": x.region, "status": x.status,
            "lat": x.lat, "lng": x.lng, "attributes": x.attributes, "sound": not rules.problems(history),
            "history": [{"kind": y.kind, "at": y.at, "note": y.note} for y in history if y.kind in SHOWN]}


@dataclass
class Code:
    code: str


@query("lots.public.trace", permission=VIEW, anonymous=True, limits=LIMITS)
def trace(ctx: Context, data: Code) -> dict[str, Any]:
    """A public lot and every public lot that went into it, back to where they started."""
    x = store().lots.by_code(data.code.strip().upper()[:20])
    if x is None or not x.public:
        raise NotFound(code="no_such_lot")
    with system_context(x.container_id):
        back = [y for k in keeping.reach(x.id, "up")[:100] if (y := store().lots.get(k)) is not None and y.public]
        return {**story(x), "from": [story(y) for y in back]}


OPERATIONS = [trace]
