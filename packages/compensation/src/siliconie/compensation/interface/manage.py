"""A place's compensation, for its HR and payroll people (``manage``)."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, fields
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query
from siliconie.kernel.client import allowed

from ..application import benefits, pay
from ..application.ports import refusals, store, today
from ..domain import entities as e
from . import shapes

MANAGE = ["manage"]
READ, WRITE, APPROVE = "compensation.read", "compensation.manage", "compensation.approve"
PERMISSIONS = [READ, WRITE, APPROVE]


def given_of(data: Any, leave: tuple[str, ...] = ("id",)) -> dict[str, Any]:
    return {f.name: v for f in fields(data) if f.name not in leave and (v := getattr(data, f.name)) is not None}


@dataclass
class One:
    id: UUID


@dataclass
class Who:
    person: UUID


# -- pay ------------------------------------------------------------------------------------------------------------
@query("compensation.pay.show", permission=READ, audiences=MANAGE)
def pay_show(ctx: Context, data: Who) -> dict[str, Any]:
    """What someone is paid today, a month's worth by currency, every line they had, their job's pay range, their last
    rating (with appraisals) and their benefits."""
    return shapes.person(ctx.container.id, data.person, history=True)


@query("compensation.pay.list", permission=READ, audiences=MANAGE)
def pay_list(ctx: Context) -> dict[str, Any]:
    """Everyone paid here today, with a month's base and allowances by currency; and the place's totals."""
    by_person: dict[UUID, list[e.Line]] = defaultdict(list)
    for x in store().lines.of_place(ctx.container.id, today()):
        by_person[x.person_id].append(x)
    who = shapes.names(by_person)
    rows = [{"person": p, "name": who.get(p, ""), "monthly": {k: str(v) for k, v in pay.totals(found).items()}}
            for p, found in by_person.items()]
    every = pay.totals([x for found in by_person.values() for x in found])
    return {"items": sorted(rows, key=lambda r: r["name"]), "monthly": {k: str(v) for k, v in every.items()}}


@dataclass
class ChangeFilter(Page):
    status: str = ""  # proposed, applied, declined or cancelled
    person: UUID | None = None


@query("compensation.change.list", permission=READ, audiences=MANAGE)
def change_list(ctx: Context, data: ChangeFilter) -> dict[str, Any]:
    out = page_of(ctx, lambda after, limit: store().changes.page(
        ctx.container.id, after, limit, status=data.status if data.status in e.CHANGE_STATUSES else "",
        person=data.person), data, lambda x: x)
    return {**out, "items": shapes.changes(out["items"])}


@dataclass
class Propose:
    person: UUID
    kind: str  # base, allowance, bonus, or end (a line)
    amount: str | None = None
    currency: str | None = None
    frequency: str | None = None  # hourly, daily, weekly, fortnightly, monthly or yearly; a bonus is paid once
    name: str | None = None  # of an allowance, such as Housing
    start_on: date | None = None  # from when; for a bonus, the day it is paid
    end_on: date | None = None  # of an allowance, or of the line an end ends
    line: UUID | None = None  # the line to end
    reason: str | None = None  # hire, raise, promotion, adjustment, correction, bonus or allowance
    note: str = ""


@command("compensation.change.propose", permission=WRITE, audiences=MANAGE)
def change_propose(ctx: Context, data: Propose) -> dict[str, Any]:
    """Propose a change to someone's pay. Someone else approves it, never the person paid; where the place turned
    ``compensation.two_person`` off, an approver's own proposal is applied at once."""
    with refusals():
        x = pay.propose(ctx, data.person, given_of(data, ("person",)), as_manager=False)
        if not ctx.settings("compensation.two_person") and allowed(ctx, APPROVE):
            x = pay.at_once(ctx, x)
    return shapes.changes([x])[0]


@dataclass
class Decide:
    id: UUID
    approve: bool
    note: str = ""  # needed to decline


@command("compensation.change.decide", permission=APPROVE, audiences=MANAGE)
def change_decide(ctx: Context, data: Decide) -> dict[str, Any]:
    """Approve (it is applied) or decline a proposal: not your own, nor one about you."""
    with refusals():
        return shapes.changes([pay.decide(ctx, data.id, data.approve, data.note)])[0]


@command("compensation.change.cancel", permission=WRITE, audiences=MANAGE)
def change_cancel(ctx: Context, data: One) -> dict[str, Any]:
    """Take back your own proposal before it is decided."""
    with refusals():
        return shapes.changes([pay.cancel(ctx, data.id)])[0]


# -- benefits -------------------------------------------------------------------------------------------------------
@query("compensation.plan.list", permission=READ, audiences=MANAGE)
def plan_list(ctx: Context) -> dict[str, Any]:
    return {"items": [shapes.plan(p) for p in store().plans.of(ctx.container.id)]}


@dataclass
class PlanDetails:
    name: str | None = None
    type: str | None = None  # health, pension, life, dental, transport, education, meals or other
    description: str | None = None
    provider: str | None = None
    cost: str | None = None  # a month, for one person
    currency: str | None = None
    employer_share: str | None = None  # percent of the cost the place pays
    dependants: int | None = None  # how many a person may add
    self_enrol: bool | None = None  # members may join it themselves


@command("compensation.plan.create", permission=WRITE, audiences=MANAGE)
def plan_create(ctx: Context, data: PlanDetails) -> dict[str, Any]:
    with refusals():
        return shapes.plan(benefits.create(ctx, given_of(data)))


@dataclass(kw_only=True)
class UpdatePlan(PlanDetails):
    id: UUID


@command("compensation.plan.update", permission=WRITE, audiences=MANAGE)
def plan_update(ctx: Context, data: UpdatePlan) -> dict[str, Any]:
    with refusals():
        return shapes.plan(benefits.change(ctx, data.id, given_of(data)))


@dataclass
class Retire:
    id: UUID
    retired: bool = True


@command("compensation.plan.retire", permission=WRITE, audiences=MANAGE)
def plan_retire(ctx: Context, data: Retire) -> dict[str, Any]:
    """Retired: nobody new joins; those in it stay until ended."""
    with refusals():
        return shapes.plan(benefits.retire(ctx, data.id, data.retired))


@dataclass
class BenefitFilter:
    plan: UUID | None = None
    person: UUID | None = None
    status: str = ""  # active or ended


@query("compensation.benefit.list", permission=READ, audiences=MANAGE)
def benefit_list(ctx: Context, data: BenefitFilter) -> dict[str, Any]:
    return {"items": shapes.benefits(store().benefits.of(ctx.container.id, plan=data.plan, person=data.person,
                                                         status=data.status if data.status in (e.ACTIVE, e.ENDED)
                                                         else ""))}


@dataclass
class Enrol:
    plan: UUID
    person: UUID
    start_on: date | None = None
    dependants: list[Any] | None = None  # [{"name", "relation"}]


@command("compensation.benefit.enrol", permission=WRITE, audiences=MANAGE)
def benefit_enrol(ctx: Context, data: Enrol) -> dict[str, Any]:
    with refusals():
        return shapes.benefits([benefits.enrol(ctx, data.plan, data.person, start_on=data.start_on,
                                               dependants=data.dependants)])[0]


@dataclass
class Dependants:
    id: UUID
    dependants: list[Any]


@command("compensation.benefit.dependants", permission=WRITE, audiences=MANAGE)
def benefit_dependants(ctx: Context, data: Dependants) -> dict[str, Any]:
    with refusals():
        return shapes.benefits([benefits.change_dependants(ctx, data.id, data.dependants, by_self=False)])[0]


@dataclass
class End:
    id: UUID
    end_on: date | None = None


@command("compensation.benefit.end", permission=WRITE, audiences=MANAGE)
def benefit_end(ctx: Context, data: End) -> dict[str, Any]:
    with refusals():
        return shapes.benefits([benefits.end(ctx, data.id, data.end_on, by_self=False)])[0]


OPERATIONS = [pay_show, pay_list, change_list, change_propose, change_decide, change_cancel, plan_list, plan_create,
              plan_update, plan_retire, benefit_list, benefit_enrol, benefit_dependants, benefit_end]
