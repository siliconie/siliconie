"""Prescribing (``member``): a patient whose record is linked to them sees their own prescriptions."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from siliconie.kernel import Context, query

from ..application import prescribing
from . import shapes

MEMBER = ["member"]
MINE = "prescribing.mine"
PERMISSIONS = [MINE]


@dataclass
class Nothing:
    pass


@query("prescribing.mine.list", permission=MINE, audiences=MEMBER)
def mine_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"items": [shapes.own(p) for p in prescribing.mine(ctx)]}


OPERATIONS = [mine_list]
