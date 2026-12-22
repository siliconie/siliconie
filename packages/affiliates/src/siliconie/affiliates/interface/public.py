"""What anyone may do: count an opened affiliate link, and read a place's program before joining."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Limit, command, query

from ..application import programs, referrals
from . import shapes

LOOK = "affiliates.public"
CLICK_LIMIT = (Limit(60, 60, per="address"), Limit(600, 3600, per="address"))
LOOK_LIMIT = (Limit(120, 60, per="address"),)


@dataclass
class Code:
    code: str


@command("affiliates.click", permission=LOOK, anonymous=True, limits=CLICK_LIMIT)
def click(ctx: Context, data: Code) -> dict[str, Any]:
    """Someone opened a link with this code. Answers whether it is live and the place it is for. Buyers are only
    referred once they are signed in (``affiliates.referral.attribute``)."""
    return referrals.click(data.code)


@dataclass
class ByPlace:
    place: UUID | None = None  # empty: the place the call is made in


@query("affiliates.program", permission=LOOK, anonymous=True, limits=LOOK_LIMIT)
def program(ctx: Context, data: ByPlace) -> dict[str, Any]:
    """A place's program as people thinking of joining see it, or null when it has none running."""
    found = programs.of(data.place or ctx.container.id)
    if found is None or not found.active:
        return {"program": None}
    shown = shapes.program(found)
    assert shown is not None
    shown.pop("id")
    return {"program": shown}


OPERATIONS = [click, program]
