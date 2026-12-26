"""Wards (``member``): a patient whose record is linked to them sees their own stays and discharge summaries."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from siliconie.kernel import Context, query

from ..application import admitting
from . import shapes

MEMBER = ["member"]
MINE = "wards.mine"
PERMISSIONS = [MINE]


@dataclass
class Nothing:
    pass


@query("wards.mine.list", permission=MINE, audiences=MEMBER)
def mine_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"items": [shapes.own(a) for a in admitting.mine(ctx)]}


OPERATIONS = [mine_list]
