"""Deduction rules and pay runs."""
from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from siliconie.compensation.interface import api as compensation
from siliconie.employment.interface import api as employment

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Approved, Paid
from .ports import as_uuid, now, store


# -- deductions -----------------------------------------------------------------------------------------------------
def deduction(ctx: Context, key: Any) -> e.Deduction:
    found = store().deductions.get(as_uuid(key, "no_such_deduction"))
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_deduction")
    return found


def _shape(d: e.Deduction, given: dict[str, Any]) -> e.Deduction:
    if "name" in given:
        name = str(given["name"] or "").strip()
        if not name or len(name) > 120:
            raise Rejected("name", "required")
        d.name = name
    if "kind" in given:
        if given["kind"] not in e.DEDUCTION_KINDS:
            raise Rejected("kind", "invalid_deduction_kind")
        d.kind = given["kind"]
    if "basis" in given:
        if given["basis"] not in e.BASES:
            raise Rejected("basis", "invalid_basis")
        d.basis = given["basis"]
    if given.get("rate") is not None:
        d.rate = rules.percent(given["rate"])
    if given.get("amount") is not None:
        d.amount = rules.money(given["amount"], "amount")
    if given.get("bands") is not None:
        d.bands = rules.bands(given["bands"])
    for flag in ("before_tax", "employer", "active"):
        if given.get(flag) is not None:
            setattr(d, flag, bool(given[flag]))
    if given.get("position") is not None:
        d.position = int(given["position"])
    need = {e.PERCENT: ("rate", d.rate), e.FIXED: ("amount", d.amount), e.BANDS: ("bands", d.bands)}[d.kind]
    if not need[1]:
        raise Rejected(need[0], "required")
    if d.before_tax and d.employer:
        raise Rejected("employer", "employer_not_before_tax")
    return d


def add_deduction(ctx: Context, given: dict[str, Any]) -> e.Deduction:
    d = _shape(e.Deduction(id=new_id(), container_id=ctx.container.id, name="", kind=e.PERCENT,
                           position=len(store().deductions.of(ctx.container.id)), created_at=now()),
               {"kind": e.PERCENT, **given})
    store().deductions.add(d)
    ctx.changed("payroll.deduction", resource=d.id)
    return d


def change_deduction(ctx: Context, key: Any, given: dict[str, Any]) -> e.Deduction:
    d = _shape(deduction(ctx, key), given)
    store().deductions.save(d)
    ctx.changed("payroll.deduction", resource=d.id)
    return d


def template(ctx: Context, name: str) -> list[e.Deduction]:
    """Add a country's usual rules; those with the same name are left as they are."""
    rows = rules.TEMPLATES.get(name)
    if rows is None:
        raise Rejected("template", "no_such_deduction_template")
    have = {d.name for d in store().deductions.of(ctx.container.id)}
    return [add_deduction(ctx, dict(r)) for r in rows if r["name"] not in have]


# -- runs -----------------------------------------------------------------------------------------------------------
def run(ctx: Context, key: Any, *, lock: bool = False) -> e.Run:
    k = as_uuid(key, "no_such_run")
    found = store().runs.locked(k) if lock else store().runs.get(k)
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_run")
    return found


def _earnings(place: UUID, person: UUID, r: e.Run) -> tuple[list[dict[str, Any]], list[str]]:
    lines, left = [], []
    for x in compensation.pay_on(place, person, r.end_on):
        if x["kind"] == "bonus":
            continue
        if x["currency"] != r.currency:
            left.append(f"{x['name']} ({x['currency']})")
            continue
        lines.append({"name": x["name"] or x["kind"].capitalize(), "amount": x["monthly"]})
    for x in compensation.bonuses(place, person, r.start_on, r.end_on):
        if x["currency"] != r.currency:
            left.append(f"{x['name']} ({x['currency']})")
            continue
        lines.append({"name": x["name"] or "Bonus", "amount": x["amount"]})
    return lines, left


def work_out(ctx: Context, r: e.Run) -> None:
    """Payslips for everyone in the run, again from what they are paid now."""
    s = store()
    s.payslips.clear(r.id)
    rules_ = s.deductions.of(r.container_id)
    people = r.people or employment.staff(r.container_id)
    totals = dict.fromkeys(("gross", "deductions", "employer", "net"), e.CENT * 0)
    for person in people:
        earnings, left = _earnings(r.container_id, person, r)
        if not earnings and not left:
            left = ["no pay set"]
        got = rules.slip(earnings, rules_)
        slip = e.Payslip(id=new_id(), run_id=r.id, container_id=r.container_id, person_id=person,
                         currency=r.currency, lines=got["lines"], gross=got["gross"], taxable=got["taxable"],
                         deductions=got["deductions"], employer=got["employer"], net=got["net"], left_out=left)
        s.payslips.add(slip)
        for k in totals:
            totals[k] += getattr(slip, k)
    r.gross, r.deductions, r.employer, r.net = totals["gross"], totals["deductions"], totals["employer"], totals["net"]
    r.prepared_by, r.prepared_at = ctx.actor.id, now()


def create(ctx: Context, given: dict[str, Any]) -> e.Run:
    start, end = given["start_on"], given["end_on"]
    pay_on = given.get("pay_on") or end
    rules.period(start, end, pay_on)
    currency = str(given.get("currency") or "").strip().upper()
    if len(currency) != 3:
        raise Rejected("currency", "invalid_currency")
    people = [as_uuid(p, "no_such_person") for p in given.get("people") or []]
    for p in people:
        if not employment.employed(ctx.container.id, p):
            raise Rejected("people", "not_on_the_staff")
    r = e.Run(id=new_id(), container_id=ctx.container.id, start_on=start, end_on=end, pay_on=pay_on,
              currency=currency, people=people, note=str(given.get("note") or "")[:1000], created_at=now())
    work_out(ctx, r)
    store().runs.add(r)
    ctx.changed("payroll.run", resource=r.id)
    return r


def again(ctx: Context, key: Any) -> e.Run:
    r = run(ctx, key, lock=True)
    if r.status != e.DRAFT:
        raise Refused(f"run_{r.status}")
    work_out(ctx, r)
    store().runs.save(r)
    ctx.changed("payroll.run", resource=r.id)
    return r


def approve(ctx: Context, key: Any) -> e.Run:
    """By someone other than whoever prepared it, whose own pay is not in it, unless the place is run by one person."""
    r = run(ctx, key, lock=True)
    if r.status != e.DRAFT:
        raise Refused(f"run_{r.status}")
    alone = bool(ctx.settings("payroll.one_person"))
    if not alone and r.prepared_by == ctx.actor.id:
        raise Refused("prepared_it_yourself")
    if any(p.person_id == ctx.actor.id for p in store().payslips.of_run(r.id)):
        raise Refused("own_pay_in_run")
    r.status, r.approved_by, r.approved_at = e.APPROVED, ctx.actor.id, now()
    store().runs.save(r)
    ctx.emit(Approved(run=r.id, container=r.container_id, by=ctx.actor.id))
    ctx.changed("payroll.run", resource=r.id)
    return r


def _started(r: e.Run) -> bool:
    return any(s.payout for s in store().payslips.of_run(r.id))


def reopen(ctx: Context, key: Any) -> e.Run:
    r = run(ctx, key, lock=True)
    if r.status != e.APPROVED:
        raise Refused(f"run_{r.status}")
    if _started(r):
        raise Refused("payouts_started")
    r.status, r.approved_by, r.approved_at = e.DRAFT, None, None
    store().runs.save(r)
    ctx.changed("payroll.run", resource=r.id)
    return r


def pay(ctx: Context, key: Any, reference: str, paid_on: date | None) -> e.Run:
    """Record that the money went out, by bank or mobile money, with its reference."""
    r = run(ctx, key, lock=True)
    if r.status != e.APPROVED:
        raise Refused(f"run_{r.status}")
    if _started(r):
        raise Refused("payouts_started")
    reference = str(reference or "").strip()
    if not reference:
        raise Rejected("reference", "required")
    r.status, r.paid_at, r.paid_on, r.reference = e.PAID, now(), paid_on or now().date(), reference[:200]
    store().runs.save(r)
    ctx.emit(Paid(run=r.id, container=r.container_id, by=ctx.actor.id))
    ctx.changed("payroll.run", resource=r.id)
    return r


def cancel(ctx: Context, key: Any) -> e.Run:
    r = run(ctx, key, lock=True)
    if r.status not in (e.DRAFT, e.APPROVED):
        raise Refused(f"run_{r.status}")
    if _started(r):
        raise Refused("payouts_started")
    r.status = e.CANCELLED
    store().runs.save(r)
    ctx.changed("payroll.run", resource=r.id)
    return r


def own_slip(ctx: Context, key: Any) -> e.Payslip:
    """One of the caller's payslips, from an approved or paid run."""
    slip = store().payslips.get(as_uuid(key, "no_such_payslip"))
    if slip is None or slip.person_id != ctx.actor.id:
        raise Refused("no_such_payslip")
    r = store().runs.get(slip.run_id)
    if r is None or r.status not in (e.APPROVED, e.PAID):
        raise Refused("no_such_payslip")
    return slip
