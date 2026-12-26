"""Immunisations (``member``): a patient or parent whose record is linked to them sees its immunisation card."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from siliconie.kernel import Context, query

from ..application import giving
from . import shapes

MEMBER = ["member"]
MINE = "immunisations.mine"
PERMISSIONS = [MINE]


@dataclass
class Nothing:
    pass


@query("immunisations.mine.list", permission=MINE, audiences=MEMBER)
def mine_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"items": [shapes.own(p, rows) for p, rows in giving.mine(ctx)]}


OPERATIONS = [mine_list]
