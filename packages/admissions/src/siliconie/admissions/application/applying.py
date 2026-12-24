"""Applications: sent by the applicant or a guardian, decided by the place, answered by the applicant."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, jobs, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from . import intakes
from .events import Admitted, Applied, Decided
from .ports import now, store

EXPIRE = "admissions.offer.expire"
MOST_FROM_ONE = 10  # applications one person sends to one intake (children, say)
DETAILS = ("date_of_birth", "sex", "email", "phone", "previous_school", "guardian_name", "guardian_relation",
           "guardian_phone", "guardian_email", "statement")


def application(ctx: Context, key: UUID) -> e.Application:
    found = store().applications.get(key)
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_admission_application")
    return found


def own(ctx: Context, key: UUID) -> e.Application:
    a = application(ctx, key)
    if a.applied_by != ctx.actor.id:
        raise Refused("no_such_admission_application")
    return a


def _details(a: e.Application, given: dict[str, Any]) -> None:
    a.name = rules.text(given.get("name", a.name), "name", 120, needed=True)
    if isinstance(given.get("date_of_birth"), date):
        if given["date_of_birth"] > date.today():
            raise Rejected("date_of_birth", "born_in_future")
        a.date_of_birth = given["date_of_birth"]
    if "sex" in given:
        if given["sex"] not in e.SEXES:
            raise Rejected("sex", "invalid_sex")
        a.sex = given["sex"]
    for f, most in (("previous_school", 200), ("guardian_name", 120), ("guardian_relation", 40),
                    ("statement", 4000)):
        if f in given:
            setattr(a, f, rules.text(given[f], f, most))
    for f in ("email", "guardian_email"):
        if f in given:
            setattr(a, f, rules.email(given[f], f))
    for f in ("phone", "guardian_phone"):
        if f in given:
            setattr(a, f, rules.phone(given[f], f))
    if not (a.email or a.phone or a.guardian_email or a.guardian_phone):
        raise Rejected("phone", "give_a_way_to_reach")


def apply(ctx: Context, intake_id: UUID, given: dict[str, Any]) -> e.Application:
    i = store().intakes.locked(intake_id)
    if i is None or i.container_id != ctx.container.id:
        raise Refused("no_such_intake")
    if not intakes.taking(i, date.today()):
        raise Refused("intake_not_taking")
    mine = [x for x in store().applications.sent_by(ctx.actor.id, ctx.container.id) if x.intake_id == i.id]
    if len(mine) >= MOST_FROM_ONE:
        raise Refused("too_many_applications")
    name = rules.text(given.get("name"), "name", 120, needed=True)
    if any(x.status in e.LIVE and x.name.casefold() == name.casefold() for x in mine):
        raise Refused("already_applying")
    at = now()
    a = e.Application(id=new_id(), container_id=ctx.container.id, intake_id=i.id,
                      number=f"{store().applications.in_place(ctx.container.id) + 1:05d}", name=name,
                      applied_by=ctx.actor.id, person_id=ctx.actor.id if given.get("for_self") else None,
                      submitted_at=at, changed_at=at)
    _details(a, given)
    store().applications.add(a)
    ctx.emit(Applied(application=a.id, intake=i.id, container=i.container_id))
    return a


def amend(ctx: Context, key: UUID, given: dict[str, Any]) -> e.Application:
    """The applicant corrects their details while nothing is decided."""
    a = own(ctx, key)
    if a.status not in (e.SUBMITTED, e.REVIEWING, e.WAITLISTED):
        raise Refused("application_decided")
    _details(a, given)
    a.changed_at = now()
    store().applications.save(a)
    return a


def _move(ctx: Context, a: e.Application, action: str, status: str, *, decided: bool = True) -> e.Application:
    rules.may(action, a.status)
    a.status, a.changed_at = status, now()
    if decided:
        a.decided_at = a.changed_at
    store().applications.save(a)
    ctx.emit(Decided(application=a.id, container=a.container_id, status=status, by=ctx.actor.id))
    return a


def review(ctx: Context, key: UUID, given: dict[str, Any]) -> e.Application:
    a = application(ctx, key)
    rules.may("review", a.status)
    if "score" in given:
        a.score = rules.score(given["score"])
    if "note" in given:
        a.note = rules.text(given["note"], "note", 4000)
    a.status, a.reviewed_by, a.changed_at = e.REVIEWING if a.status == e.SUBMITTED else a.status, ctx.actor.id, now()
    store().applications.save(a)
    return a


def waitlist(ctx: Context, key: UUID) -> e.Application:
    a = application(ctx, key)
    a.reviewed_by = ctx.actor.id
    return _move(ctx, a, "waitlist", e.WAITLISTED)


def offer(ctx: Context, key: UUID, expires_on: date | None) -> e.Application:
    a = application(ctx, key)
    i = store().intakes.locked(a.intake_id)
    rules.may("offer", a.status)
    if i.seats is not None and store().applications.counted(i.id, e.HOLDING) >= i.seats:
        raise Refused("intake_full")
    if expires_on is not None and expires_on < date.today():
        raise Rejected("expires_on", "offer_expires_in_past")
    a.offer_expires_on, a.reviewed_by = expires_on, ctx.actor.id
    _move(ctx, a, "offer", e.OFFERED)
    if expires_on is not None:
        jobs.schedule(EXPIRE, {"id": str(a.id)}, container=a.container_id,
                      at=datetime.combine(expires_on + timedelta(days=1), time(), tzinfo=timezone.utc),
                      key=f"admissions:expire:{a.id}:{expires_on.isoformat()}")
    return a


def reject(ctx: Context, key: UUID, reason: str) -> e.Application:
    a = application(ctx, key)
    a.reason, a.reviewed_by = rules.text(reason, "reason", 2000), ctx.actor.id
    return _move(ctx, a, "reject", e.REJECTED)


def answer(ctx: Context, key: UUID, accept: bool, *, as_staff: bool = False) -> e.Application:
    """The applicant (or the place, on their word) takes up or turns down an offer."""
    a = application(ctx, key) if as_staff else own(ctx, key)
    if accept and a.offer_expires_on is not None and a.offer_expires_on < date.today():
        raise Refused("place_offer_expired")
    return _move(ctx, a, "accept" if accept else "decline", e.ACCEPTED if accept else e.DECLINED)


def withdraw(ctx: Context, key: UUID) -> e.Application:
    return _move(ctx, own(ctx, key), "withdraw", e.WITHDRAWN)


def admit(ctx: Context, key: UUID) -> e.Application:
    a = application(ctx, key)
    i = store().intakes.get(a.intake_id)
    _move(ctx, a, "admit", e.ADMITTED)
    ctx.emit(Admitted(application=a.id, intake=i.id, container=a.container_id, programme=i.programme_id,
                      stage=i.stage, period=i.period_id, by=ctx.actor.id))
    return a


def expire_due(ctx: Context, key: UUID) -> str:
    a = store().applications.locked(key)
    if a is None or a.status != e.OFFERED or a.offer_expires_on is None or a.offer_expires_on >= date.today():
        return "skipped"
    a.status, a.changed_at = e.EXPIRED, now()
    store().applications.save(a)
    ctx.emit(Decided(application=a.id, container=a.container_id, status=e.EXPIRED, by=None))
    return "expired"
