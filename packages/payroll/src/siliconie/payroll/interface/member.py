"""A person's own payslips (``member``)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import payouts, running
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


@dataclass
class Nothing:
    pass


@query("payroll.mine.pay_to", permission=OWN, audiences=MEMBER)
def mine_pay_to(ctx: Context, data: Nothing) -> dict[str, Any]:
    """Where your pay goes at this place."""
    x = store().pay_to.find(ctx.container.id, ctx.actor.id)
    return {"pay_to": shapes.pay_to(x) if x else None}


@dataclass
class PayToSet:
    account: str  # your mobile money number or bank account
    method: str = "mobile_money"  # mobile_money or bank
    network: str = ""
    name: str = ""  # the name on the account


@command("payroll.mine.pay_to.set", permission=OWN, audiences=MEMBER)
def mine_pay_to_set(ctx: Context, data: PayToSet) -> dict[str, Any]:
    """Say where your pay goes at this place, if you are on its staff."""
    from siliconie.employment.interface import api as employment

    if not employment.employed(ctx.container.id, ctx.actor.id):
        from siliconie.kernel import NotFound

        raise NotFound(code="not_on_the_staff_here")
    with refusals():
        return {"pay_to": shapes.pay_to(payouts.set_pay_to(ctx, ctx.actor.id, {
            "method": data.method, "account": data.account, "network": data.network, "name": data.name},
            own=True))}


OPERATIONS = [mine_list, mine_show, mine_pay_to, mine_pay_to_set]
