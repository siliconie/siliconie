"""Labs (``member``): a patient whose record is linked to them sees their own released lab results."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from siliconie.kernel import Context, query

from ..application import testing
from . import shapes

MEMBER = ["member"]
MINE = "labs.mine"
PERMISSIONS = [MINE]


@dataclass
class Nothing:
    pass


@query("labs.mine.list", permission=MINE, audiences=MEMBER)
def mine_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"items": [shapes.own(o) for o in testing.mine(ctx)]}


OPERATIONS = [mine_list]
