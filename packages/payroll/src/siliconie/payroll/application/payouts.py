"""Paying net pay out: where each person's pay goes, sending an approved run's pay through payments (with whichever
provider the place's rules choose), trying a failed one again or paying it by hand, and the run counting as paid
once every payslip is."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id
from siliconie.kernel.isolation import system_context

from siliconie.employment.interface import api as employment

from ..domain import entities as e
from ..domain.errors import Refused, Rejected
from .events import Paid
from .ports import as_uuid, now, payouts, store
from .running import run


def _text(value: Any, name: str, limit: int, *, needed: bool = False) -> str:
    out = " ".join(str(value or "").split())
    if needed and not out:
        raise Rejected(name, "required")
    if len(out) > limit:
        raise Rejected(name, "too_long")
    return out


def set_pay_to(ctx: Context, person: Any, given: dict[str, Any], *, own: bool = False) -> e.PayTo:
    who = as_uuid(person, "no_such_person")
    if not own and not employment.employed(ctx.container.id, who):
        raise Rejected("person", "not_on_the_staff")
    method = str(given.get("method") or e.MOBILE_MONEY)
    if method not in e.PAY_TO_METHODS:
        raise Rejected("method", "invalid_pay_to_method")
    x = store().pay_to.find(ctx.container.id, who)
    new = x is None
    x = x or e.PayTo(id=new_id(), container_id=ctx.container.id, person_id=who)
    x.method = method
    x.account = _text(given.get("account"), "account", 100, needed=True)
    x.network = _text(given.get("network"), "network", 40)
    x.name = _text(given.get("name"), "name", 120)
    x.updated_by, x.updated_at = ctx.actor.id, now()
    (store().pay_to.add if new else store().pay_to.save)(x)
    ctx.changed("payroll.pay_to", resource=x.id)
    return x


def _may_pay(ctx: Context, r: e.Run) -> None:
    if r.status != e.APPROVED:
        raise Refused(f"run_{r.status}")
    if r.approved_by == ctx.actor.id and not bool(ctx.settings("payroll.one_person")):
        raise Refused("approved_it_yourself")


def _send(ctx: Context, r: e.Run, slip: e.Payslip) -> str:
    """Send one payslip's net pay. Answers what happened: sent, paid, failed, or why it was not sent."""
    if slip.net <= 0 or slip.payout in (e.SENT, e.PAID_OUT, e.BY_HAND):
        return "skipped"
    to = store().pay_to.find(r.container_id, slip.person_id)
    if to is None:
        return "no_pay_to"
    how = payouts()
    started = how.start(ctx, slip.net, r.currency, to.account, method=to.method, network=to.network, name=to.name,
                        reference=str(slip.id), description=f"Pay {r.start_on} to {r.end_on}"[:100],
                        person=slip.person_id)
    slip.payment_id = as_uuid(started.get("id"), "no_such_payslip")
    status = str(started.get("status") or "")
    slip.payout = e.PAID_OUT if status == "succeeded" else e.FAILED if status == "failed" else e.SENT
    store().payslips.save(slip)
    return slip.payout


def pay_out(ctx: Context, key: Any) -> tuple[e.Run, dict[str, Any]]:
    """Send every payslip's net pay that hasn't gone yet. Someone other than whoever approved the run sends it."""
    r = run(ctx, key, lock=True)
    _may_pay(ctx, r)
    if payouts() is None:
        raise Refused("payouts_unavailable")
    told: dict[str, Any] = {"sent": 0, "paid": 0, "failed": 0, "no_pay_to": []}
    for slip in store().payslips.of_run(r.id):
        what = _send(ctx, r, store().payslips.locked(slip.id))
        if what == "no_pay_to":
            told["no_pay_to"].append(str(slip.person_id))
        elif what in ("sent", "paid", "failed"):
            told[what] += 1
    _maybe_done(ctx, r)
    ctx.changed("payroll.run", resource=r.id)
    return store().runs.get(r.id), told


def _slip(ctx: Context, key: Any) -> tuple[e.Run, e.Payslip]:
    slip = store().payslips.locked(as_uuid(key, "no_such_payslip"))
    if slip is None or slip.container_id != ctx.container.id:
        raise Refused("no_such_payslip")
    return run(ctx, slip.run_id, lock=True), slip


def pay_slip_out(ctx: Context, key: Any) -> e.Payslip:
    """Send one payslip's pay again, after it failed or once its person has said where it goes."""
    r, slip = _slip(ctx, key)
    _may_pay(ctx, r)
    if payouts() is None:
        raise Refused("payouts_unavailable")
    if slip.payout in (e.SENT, e.PAID_OUT, e.BY_HAND):
        raise Refused("payslip_already_paid")
    if _send(ctx, r, slip) == "no_pay_to":
        raise Refused("no_pay_to")
    _maybe_done(ctx, r)
    ctx.changed("payroll.run", resource=r.id)
    return store().payslips.get(slip.id)


def by_hand(ctx: Context, key: Any, reference: str) -> e.Payslip:
    """Record that one payslip's pay went out another way, with its reference."""
    r, slip = _slip(ctx, key)
    _may_pay(ctx, r)
    if slip.payout in (e.SENT, e.PAID_OUT, e.BY_HAND):
        raise Refused("payslip_already_paid")
    slip.payout, slip.payout_reference = e.BY_HAND, _text(reference, "reference", 200, needed=True)
    store().payslips.save(slip)
    _maybe_done(ctx, r)
    ctx.changed("payroll.run", resource=r.id)
    return slip


def _maybe_done(ctx: Context, r: e.Run) -> None:
    slips = [s for s in store().payslips.of_run(r.id) if s.net > 0]
    if not slips or any(s.payout not in (e.PAID_OUT, e.BY_HAND) for s in slips):
        return
    r = store().runs.locked(r.id)
    if r.status != e.APPROVED:
        return
    r.status, r.paid_at, r.paid_on = e.PAID, now(), now().date()
    r.reference = r.reference or "Paid out per payslip"
    store().runs.save(r)
    ctx.emit(Paid(run=r.id, container=r.container_id, by=ctx.actor.id if ctx.actor else None))


def settled(ctx: Context, slip_id: UUID, succeeded: bool, payment: UUID) -> None:
    """Payments tells how a payslip's payout ended."""
    slip = store().payslips.locked(slip_id)
    if slip is None or slip.payment_id != payment or slip.payout != e.SENT:
        return
    slip.payout = e.PAID_OUT if succeeded else e.FAILED
    store().payslips.save(slip)
    with system_context(slip.container_id) as there:
        _maybe_done(there, store().runs.get(slip.run_id))
        there.changed("payroll.run", resource=slip.run_id)


def in_flight(r: e.Run) -> bool:
    return any(s.payout in (e.SENT, e.PAID_OUT) for s in store().payslips.of_run(r.id))

