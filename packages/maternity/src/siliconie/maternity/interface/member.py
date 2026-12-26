"""Maternity (``member``): a mother whose record is linked to her sees her due date and contacts."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from siliconie.kernel import Context, query

from ..application import caring
from . import shapes

MEMBER = ["member"]
MINE = "maternity.mine"
PERMISSIONS = [MINE]


@dataclass
class Nothing:
    pass


@query("maternity.mine.list", permission=MINE, audiences=MEMBER)
def mine_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"items": [shapes.own(x, contacts) for x, contacts in caring.mine(ctx)]}


OPERATIONS = [mine_list]
