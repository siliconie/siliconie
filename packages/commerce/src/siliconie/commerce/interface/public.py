"""What anyone may see: an item's reviews and their average."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Limit, Page, page_of, query

from ..application.ports import store
from . import shapes

LOOK = "commerce.public"
LOOK_LIMIT = (Limit(120, 60, per="address"),)


@dataclass
class ByItem(Page):
    item: UUID | None = None


@query("commerce.reviews", permission=LOOK, anonymous=True, limits=LOOK_LIMIT)
def reviews(ctx: Context, data: ByItem) -> dict[str, Any]:
    """An item's reviews by people who bought it, with how many there are and their average."""
    from siliconie.identity.interface import api as identity

    s = store()
    count, average = s.reviews.summary(data.item) if data.item else (0, None)

    def shape(r) -> dict[str, Any]:
        person = identity.actor(r.person)
        name = (person.display_name if person else "").split(" ")[0]
        return shapes.review(r, name)

    out = page_of(ctx, lambda after, limit: s.reviews.of_item(data.item, after, limit) if data.item else [], data,
                  shape)
    return {**out, "count": count, "average": None if average is None else str(average)}


OPERATIONS = [reviews]
