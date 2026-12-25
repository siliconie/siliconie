"""What anyone may read, signed in or not: a place's published tours and their open departures."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Limit, NotFound, query
from siliconie.kernel.isolation import system_context

from ..application.ports import store, today
from ..domain import entities as e
from . import shapes

VIEW = "tours.view"
LIMITS = (Limit(600, 60, per="address"),)


@dataclass
class Place:
    place: UUID


@query("tours.public.list", permission=VIEW, anonymous=True, limits=LIMITS)
def public_list(ctx: Context, data: Place) -> dict[str, Any]:
    try:
        with system_context(data.place):
            return {"items": [shapes.tour(t) for t in store().tours.of(data.place, status=e.PUBLISHED)]}
    except LookupError:
        raise NotFound(code="no_such_tour") from None


@dataclass
class Tour:
    place: UUID
    slug: str


@query("tours.public.tour", permission=VIEW, anonymous=True, limits=LIMITS)
def public_tour(ctx: Context, data: Tour) -> dict[str, Any]:
    """A published tour with its departures still open."""
    try:
        with system_context(data.place) as there:
            t = store().tours.with_slug(data.place, data.slug[:80])
            if t is None or t.status != e.PUBLISHED:
                raise NotFound(code="no_such_tour")
            ahead = [shapes.departure(d) for d in store().departures.of(t.id)
                     if d.status == e.SCHEDULED and d.starts_on > today(there)]
            return {**shapes.tour(t), "departures": ahead}
    except LookupError:
        raise NotFound(code="no_such_tour") from None


OPERATIONS = [public_list, public_tour]
