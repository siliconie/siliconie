"""Plans anyone may see, signed in or not: a place's public plans, or every place's."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Limit, query

from ..application import plans
from . import shapes

LOOK = "subscriptions.look"  # only this operation uses it, so anyone may
LOOK_LIMIT = (Limit(60, 60, per="address"),)


@dataclass
class Catalogue:
    place: UUID | None = None  # empty: every place's public plans


@query("subscriptions.public.plans", permission=LOOK, anonymous=True, limits=LOOK_LIMIT)
def public_plans(ctx: Context, data: Catalogue) -> dict[str, Any]:
    """Public plans, with what each gives. Subscribing needs signing in."""
    return {"plans": [shapes.plan(p, plans.parameters(p.id)) for p in plans.public(data.place)]}


OPERATIONS = [public_plans]
