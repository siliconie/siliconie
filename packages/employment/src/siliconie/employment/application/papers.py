"""Contracts behind employments, and disciplinary warnings."""
from __future__ import annotations

from datetime import datetime, time, timedelta, timezone
from typing import Any

from siliconie.kernel import Context, jobs, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from . import staff
from .events import ContractEnding, WarningIssued
from .ports import as_uuid, now, store, today

EXPIRE, REMIND = "employment.contract.expire", "employment.contract.remind"


def contract(ctx: Context, contract_id: Any) -> e.Contract:
    found = store().contracts.get(as_uuid(contract_id, "contract") or new_id())
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_contract")
    return found


def _apply(c: e.Contract, given: dict[str, Any]) -> None:
    if "kind" in given:
        c.kind = rules.one_of(given["kind"], e.CONTRACT_KINDS, "kind", "invalid_contract_kind")
    if "title" in given:
        c.title = rules.text(given["title"], "title", 120)
    if "terms" in given:
        c.terms = rules.long_text(given["terms"], "terms")
    for name in ("start_on", "end_on", "signed_on"):
        if name in given:
            setattr(c, name, rules.day(given[name], name))
    rules.window(c.start_on, c.end_on)
    if c.kind == "fixed_term" and c.end_on is None:
        raise Rejected("end_on", "required")


def add(ctx: Context, employment_id: Any, given: dict[str, Any]) -> e.Contract:
    m = staff.employment(ctx, employment_id)
    if m.status == e.ENDED:
        raise Refused("employment_ended")
    c = e.Contract(id=new_id(), container_id=m.container_id, employment_id=m.id, kind="permanent",
                   start_on=m.start_on, created_at=now(), updated_at=now())
    _apply(c, {"kind": "permanent", **given})
    store().contracts.add(c)
    return activate(ctx, c.id) if given.get("activate") else c


def change(ctx: Context, contract_id: Any, given: dict[str, Any]) -> e.Contract:
    c = contract(ctx, contract_id)
    if c.status != e.DRAFT:
        raise Refused("contract_not_draft")
    _apply(c, given)
    c.updated_at = now()
    store().contracts.save(c)
    return c


def _at(day: Any) -> datetime:
    return datetime.combine(day, time(6, 0), tzinfo=timezone.utc)


def activate(ctx: Context, contract_id: Any) -> e.Contract:
    """It takes effect; an earlier active contract of the same employment ends the day before."""
    c = contract(ctx, contract_id)
    if c.status != e.DRAFT:
        raise Refused("contract_not_draft")
    m = staff.employment(ctx, c.employment_id)
    if m.status == e.ENDED:
        raise Refused("employment_ended")
    start = c.start_on or today()
    for other in store().contracts.of([m.id]):
        if other.id != c.id and other.status == e.ACTIVE:
            other.status, other.updated_at = e.ENDED, now()
            if other.end_on is None or other.end_on >= start:
                other.end_on = max(start - timedelta(days=1), other.start_on or start)
            store().contracts.save(other)
    c.status, c.start_on, c.updated_at = e.ACTIVE, start, now()
    store().contracts.save(c)
    if c.end_on is not None:
        notice = int(ctx.settings("employment.contract_notice_days") or 0)
        jobs.schedule(EXPIRE, {"id": str(c.id), "end_on": c.end_on.isoformat()}, container=c.container_id,
                      at=now() if c.end_on < today() else _at(c.end_on + timedelta(days=1)),
                      key=f"employment:expire:{c.id}:{c.end_on}")
        if notice > 0 and c.end_on - timedelta(days=notice) > today():
            jobs.schedule(REMIND, {"id": str(c.id), "end_on": c.end_on.isoformat()}, container=c.container_id,
                          at=_at(c.end_on - timedelta(days=notice)), key=f"employment:remind:{c.id}:{c.end_on}")
    staff._event(ctx, m, e.CONTRACT_EV, start, after={"contract": str(c.id), "kind": c.kind, "status": e.ACTIVE})
    return c


def finish(ctx: Context, contract_id: Any, end_on: Any) -> e.Contract:
    """End an active contract early, or cancel a draft."""
    c = contract(ctx, contract_id)
    if c.status not in (e.DRAFT, e.ACTIVE):
        raise Refused("contract_over")
    on = rules.day(end_on, "end_on") or today()
    if c.status == e.ACTIVE:
        rules.window(c.start_on, on)
        c.end_on = on
    c.status, c.updated_at = (e.ENDED if c.status == e.ACTIVE else e.CANCELLED), now()
    store().contracts.save(c)
    return c


def expire(ctx: Context, contract_id: Any, end_on: str) -> str:
    """At the day after it ends: an active contract whose end is still that day ends."""
    c = store().contracts.get(as_uuid(contract_id, "id"))
    if c is None or c.status != e.ACTIVE or c.end_on is None or c.end_on.isoformat() != end_on:
        return "idle"
    c.status, c.updated_at = e.ENDED, now()
    store().contracts.save(c)
    m = store().employments.get(c.employment_id)
    if m is not None:
        staff._event(ctx, m, e.CONTRACT_EV, c.end_on, after={"contract": str(c.id), "status": e.ENDED})
    return "ended"


def remind(ctx: Context, contract_id: Any, end_on: str) -> str:
    c = store().contracts.get(as_uuid(contract_id, "id"))
    if c is None or c.status != e.ACTIVE or c.end_on is None or c.end_on.isoformat() != end_on:
        return "idle"
    m = store().employments.get(c.employment_id)
    x = store().employees.get(m.employee_id)
    ctx.emit(ContractEnding(contract=c.id, employment=m.id, container=c.container_id, manager=m.manager_id,
                            person=x.person_id, end_on=end_on))
    return "told"


# -- warnings -------------------------------------------------------------------------------------------------------
def issue(ctx: Context, employee_id: Any, given: dict[str, Any]) -> e.Warning:
    x = staff.employee(ctx, employee_id)
    w = e.Warning(id=new_id(), container_id=x.container_id, employee_id=x.id,
                  level=rules.one_of(given.get("level") or "", e.LEVELS, "level", "invalid_warning_level"),
                  reason=rules.long_text(given.get("reason"), "reason", 5000),
                  issued_on=rules.day(given.get("issued_on"), "issued_on") or today(),
                  expires_on=rules.day(given.get("expires_on"), "expires_on"),
                  by=None if ctx.actor.system else ctx.actor.id, created_at=now())
    if not w.reason:
        raise Rejected("reason", "required")
    rules.window(w.issued_on, w.expires_on, "expires_on")
    store().warnings.add(w)
    ctx.emit(WarningIssued(warning=w.id, employee=x.id, person=x.person_id, container=x.container_id,
                           level=w.level))
    return w


def warning(ctx: Context, warning_id: Any) -> e.Warning:
    found = store().warnings.get(as_uuid(warning_id, "id") or new_id())
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_warning")
    return found


def withdraw(ctx: Context, warning_id: Any) -> e.Warning:
    w = warning(ctx, warning_id)
    w.withdrawn = True
    store().warnings.save(w)
    return w


def acknowledge(ctx: Context, warning_id: Any) -> e.Warning:
    """The employee says they have read it; only they may."""
    w = warning(ctx, warning_id)
    x = store().employees.get(w.employee_id)
    if x is None or x.person_id != ctx.actor.id or w.withdrawn:
        raise Refused("no_such_warning")
    if w.acknowledged_at is None:
        w.acknowledged_at = now()
        store().warnings.save(w)
    return w
