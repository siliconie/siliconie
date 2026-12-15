"""Roster for people (``member``): when they work, wherever they are on a crew."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from siliconie.kernel import Context, query

from ..application import crew
from . import shapes

MEMBER = ["member"]
MINE = "roster.mine"
PERMISSIONS = [MINE]


@dataclass
class Upcoming:
    start: datetime | None = None
    days: int = 14


@query("roster.shift.mine", permission=MINE, audiences=MEMBER)
def shift_mine(ctx: Context, data: Upcoming) -> list[dict[str, Any]]:
    """Your shifts from now (or ``start``) for ``days`` days, in every place you are on a crew."""
    days = max(1, min(data.days, 62))
    return [{**shapes.shift(x), "place": c.container_id} for c, x in crew.mine(ctx.actor.id, data.start or ctx.now,
                                                                                 days)]


OPERATIONS = [shift_mine]
