"""Visits (``member``): a patient whose record is linked to them sees their own finished visits."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from siliconie.kernel import Context, query

from ..application import visiting
from . import shapes

MEMBER = ["member"]
MINE = "visits.mine"
PERMISSIONS = [MINE]


@dataclass
class Nothing:
    pass


@query("visits.mine.list", permission=MINE, audiences=MEMBER)
def mine_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"items": [shapes.own(v) for v in visiting.mine(ctx)]}


OPERATIONS = [mine_list]
