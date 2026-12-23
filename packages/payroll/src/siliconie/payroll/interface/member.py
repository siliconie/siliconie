"""A person's own payslips (``member``)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, page_of, query

from ..application import running
from ..application.ports import refusals, store
from . import shapes

MEMBER = ["member"]
OWN = "payroll.mine"
PERMISSIONS = [OWN]


@query("payroll.mine.list", permission=OWN, audiences=MEMBER)
def mine_list(ctx: Context, data: Page) -> dict[str, Any]:
    """Your payslips from approved runs, everywhere you are paid, newest first."""
    runs = store().payslips.runs_shown(ctx.actor.id)
    return page_of(ctx, lambda after, limit: store().payslips.of_person(ctx.actor.id, after, limit, runs), data,
                   shapes.payslip)


@dataclass
class One:
    id: UUID


@query("payroll.mine.show", permission=OWN, audiences=MEMBER)
def mine_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        slip = running.own_slip(ctx, data.id)
    r = store().runs.get(slip.run_id)
    return {**shapes.payslip(slip), "start_on": r.start_on, "end_on": r.end_on, "pay_on": r.pay_on,
            "status": r.status}


OPERATIONS = [mine_list, mine_show]
