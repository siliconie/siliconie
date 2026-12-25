"""Patients (``member``): a patient sees their own record at a place, and who looked at it."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, query

from ..application import records
from ..application.ports import refusals, store
from . import shapes

MEMBER = ["member"]
MINE = "patients.mine"
PERMISSIONS = [MINE]


@dataclass
class Nothing:
    pass


@query("patients.mine.list", permission=MINE, audiences=MEMBER)
def mine_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"items": [shapes.patient(p, clinical=True) for p in records.mine(ctx)]}


@dataclass
class One:
    id: UUID


@query("patients.mine.accesses", permission=MINE, audiences=MEMBER)
def mine_accesses(ctx: Context, data: One) -> dict[str, Any]:
    """Who at the place looked at or changed one's own record."""
    with refusals():
        p = records.my_record(ctx, data.id)
        return {"items": [shapes.access(a) for a in store().accesses.of(p.id)]}


OPERATIONS = [mine_list, mine_accesses]
