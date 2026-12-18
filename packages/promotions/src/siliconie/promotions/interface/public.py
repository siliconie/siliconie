"""What anyone may see: a place's sales on now, such as free delivery over an amount."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Limit, query

from ..application import pricing
from . import shapes

LOOK = "promotions.public"
LOOK_LIMIT = (Limit(120, 60, per="address"),)


@dataclass
class ByPlace:
    place: UUID


@query("promotions.deals", permission=LOOK, anonymous=True, limits=LOOK_LIMIT)
def deals(ctx: Context, data: ByPlace) -> dict[str, Any]:
    """A place's sales on now: prices off, bundle prices and free delivery. Codes are not listed."""
    return {"deals": [shapes.deal(p) for p in pricing.deals(data.place)]}


OPERATIONS = [deals]
