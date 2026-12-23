"""A place's payroll, for the people who run it (``manage``)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import running
from ..application.ports import refusals, store

from . import shapes

MANAGE = ["manage"]
READ, RUN, APPROVE = "payroll.read", "payroll.run", "payroll.approve"
PERMISSIONS = [READ, RUN, APPROVE]


def given_of(data: Any) -> dict[str, Any]:
    return {k: v for k, v in vars(data).items() if k != "id" and v is not None}


@query("payroll.deduction.list", permission=READ, audiences=MANAGE)
def deduction_list(ctx: Context) -> dict[str, Any]:
    return {"items": [shapes.deduction(d) for d in store().deductions.of(ctx.container.id)]}


@dataclass
class Rule:
    name: str | None = None
    kind: str | None = None  # percent, fixed or bands
    basis: str | None = None  # gross or taxable
    rate: Decimal | None = None  # percent
    amount: Decimal | None = None
    bands: list[dict[str, Any]] | None = None  # [{"over": "270000", "rate": "8"}, ...]
    before_tax: bool | None = None
    employer: bool | None = None
    active: bool | None = None
    position: int | None = None


@command("payroll.deduction.create", permission=RUN, audiences=MANAGE)
def deduction_create(ctx: Context, data: Rule) -> dict[str, Any]:
    with refusals():
        return shapes.deduction(running.add_deduction(ctx, given_of(data)))


@dataclass(kw_only=True)
class RuleChange(Rule):
    id: UUID


@command("payroll.deduction.update", permission=RUN, audiences=MANAGE)
def deduction_update(ctx: Context, data: RuleChange) -> dict[str, Any]:
    """Change a rule, or switch it off with ``active: false``. Runs already approved keep what they worked out."""
    with refusals():
        return shapes.deduction(running.change_deduction(ctx, data.id, given_of(data)))


@dataclass
class Template:
    template: str = "tz_mainland"


@command("payroll.deduction.template", permission=RUN, audiences=MANAGE)
def deduction_template(ctx: Context, data: Template) -> dict[str, Any]:
    """Add a country's usual deductions (``tz_mainland``: PAYE, NSSF, SDL, WCF). Check the rates first."""
    with refusals():
        return {"items": [shapes.deduction(d) for d in running.template(ctx, data.template)]}


@dataclass
class Runs(Page):
    status: str = ""


@query("payroll.run.list", permission=READ, audiences=MANAGE)
def run_list(ctx: Context, data: Runs) -> dict[str, Any]:
    return page_of(ctx, lambda after, limit: store().runs.page(
        ctx.container.id, after, limit, [data.status] if data.status else []), data, shapes.run)


@dataclass
class One:
    id: UUID


@query("payroll.run.show", permission=READ, audiences=MANAGE)
def run_show(ctx: Context, data: One) -> dict[str, Any]:
    """A run with everyone's payslip."""
    with refusals():
        r = running.run(ctx, data.id)
    return {**shapes.run(r), "payslips": [shapes.payslip(p) for p in store().payslips.of_run(r.id)]}


@dataclass
class Create:
    start_on: date
    end_on: date
    currency: str
    pay_on: date | None = None  # the day money goes out; the last day if not given
    people: list[UUID] = field(default_factory=list)  # only these; everyone on the staff if none
    note: str = ""


@command("payroll.run.create", permission=RUN, audiences=MANAGE)
def run_create(ctx: Context, data: Create) -> dict[str, Any]:
    """Prepare a run: everyone's payslip is worked out now, as a draft."""
    with refusals():
        r = running.create(ctx, vars(data))
    return {**shapes.run(r), "payslips": [shapes.payslip(p) for p in store().payslips.of_run(r.id)]}


@command("payroll.run.recalculate", permission=RUN, audiences=MANAGE)
def run_recalculate(ctx: Context, data: One) -> dict[str, Any]:
    """Work a draft out again, after pay or deductions changed."""
    with refusals():
        r = running.again(ctx, data.id)
    return {**shapes.run(r), "payslips": [shapes.payslip(p) for p in store().payslips.of_run(r.id)]}


@command("payroll.run.approve", permission=APPROVE, audiences=MANAGE)
def run_approve(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.run(running.approve(ctx, data.id))


@command("payroll.run.reopen", permission=APPROVE, audiences=MANAGE)
def run_reopen(ctx: Context, data: One) -> dict[str, Any]:
    """Make an approved run that was not paid a draft again."""
    with refusals():
        return shapes.run(running.reopen(ctx, data.id))


@dataclass
class Pay:
    id: UUID
    reference: str  # the bank or mobile money reference of the payment
    paid_on: date | None = None


@command("payroll.run.pay", permission=APPROVE, audiences=MANAGE)
def run_pay(ctx: Context, data: Pay) -> dict[str, Any]:
    with refusals():
        return shapes.run(running.pay(ctx, data.id, data.reference, data.paid_on))


@command("payroll.run.cancel", permission=RUN, audiences=MANAGE)
def run_cancel(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.run(running.cancel(ctx, data.id))


OPERATIONS = [deduction_list, deduction_create, deduction_update, deduction_template, run_list, run_show,
              run_create, run_recalculate, run_approve, run_reopen, run_pay, run_cancel]
