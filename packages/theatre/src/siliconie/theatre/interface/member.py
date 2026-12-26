"""Theatre (``member``): a patient whose record is linked to them sees their own operations."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from siliconie.kernel import Context, query

from ..application import operating
from . import shapes

MEMBER = ["member"]
MINE = "theatre.mine"
PERMISSIONS = [MINE]


@dataclass
class Nothing:
    pass


@query("theatre.mine.list", permission=MINE, audiences=MEMBER)
def mine_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"items": [shapes.own(o) for o in operating.mine(ctx)]}


OPERATIONS = [mine_list]
