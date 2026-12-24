"""Intakes and applications, for the people who run admissions (``manage``)."""
from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import applying, intakes
from ..application.ports import refusals, store
from ..domain import entities as e
from ..domain.errors import Rejected
from . import shapes

MANAGE = ["manage"]
READ, WRITE, DECIDE = "admissions.read", "admissions.manage", "admissions.decide"
PERMISSIONS = [READ, WRITE, DECIDE]


def given_of(data: Any, leave: tuple[str, ...] = ("id",)) -> dict[str, Any]:
    return {f.name: v for f in fields(data) if f.name not in leave and (v := getattr(data, f.name)) is not None}


@dataclass
class One:
    id: UUID


@dataclass
class Intakes:
    status: str = ""


@query("admissions.intake.list", permission=READ, audiences=MANAGE)
def intake_list(ctx: Context, data: Intakes) -> dict[str, Any]:
    found = store().intakes.of(ctx.container.id, statuses=[data.status] if data.status else [])
    return {"items": [shapes.intake(i, date.today()) for i in found]}


@query("admissions.intake.show", permission=READ, audiences=MANAGE)
def intake_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.intake(intakes.intake(ctx, data.id), date.today())


@dataclass
class IntakeDetails:
    name: str | None = None
    opens_on: date | None = None
    closes_on: date | None = None
    seats: int | None = None
    requirements: str | None = None


@dataclass(kw_only=True)
class IntakeCreate(IntakeDetails):
    programme: UUID
    period: UUID  # the year or term it starts in
    stage: int = 1


@command("admissions.intake.create", permission=WRITE, audiences=MANAGE)
def intake_create(ctx: Context, data: IntakeCreate) -> dict[str, Any]:
    """Make an intake, as a draft; open it to take applications."""
    with refusals():
        return shapes.intake(intakes.create(ctx, given_of(data)), date.today())


@dataclass(kw_only=True)
class IntakeUpdate(IntakeDetails):
    id: UUID
    clear: list[str] | None = None  # opens_on, closes_on, seats: set to none


@command("admissions.intake.update", permission=WRITE, audiences=MANAGE)
def intake_update(ctx: Context, data: IntakeUpdate) -> dict[str, Any]:
    with refusals():
        given = given_of(data, ("id", "clear"))
        for f in data.clear or []:
            if f in ("opens_on", "closes_on", "seats"):
                given[f] = None
        return shapes.intake(intakes.change(ctx, data.id, given), date.today())


@command("admissions.intake.open", permission=WRITE, audiences=MANAGE)
def intake_open(ctx: Context, data: One) -> dict[str, Any]:
    """Take applications, between its opening and closing days if it has them."""
    with refusals():
        return shapes.intake(intakes.move(ctx, data.id, e.OPEN), date.today())


@command("admissions.intake.close", permission=WRITE, audiences=MANAGE)
def intake_close(ctx: Context, data: One) -> dict[str, Any]:
    """Stop taking applications; those sent are still decided."""
    with refusals():
        return shapes.intake(intakes.move(ctx, data.id, e.CLOSED), date.today())


@command("admissions.intake.remove", permission=WRITE, audiences=MANAGE)
def intake_remove(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        intakes.remove(ctx, data.id)
    return {"removed": True}


@dataclass
class Filter(Page):
    intake: UUID | None = None
    status: str = ""
    q: str = ""  # name, number, email, phone or guardian


@query("admissions.application.list", permission=READ, audiences=MANAGE)
def application_list(ctx: Context, data: Filter) -> dict[str, Any]:
    with refusals():
        if data.status and data.status not in e.STATUSES:
            raise Rejected("status", "invalid_application_status")
    out = page_of(ctx, lambda after, limit: store().applications.page(
        ctx.container.id, after, limit, intake=data.intake, statuses=[data.status] if data.status else [],
        words=data.q[:100]), data, lambda a: a)
    return {**out, "items": [shapes.application(a, staff=True) for a in out["items"]]}


@query("admissions.application.show", permission=READ, audiences=MANAGE)
def application_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.application(applying.application(ctx, data.id), staff=True)


@dataclass
class Review:
    id: UUID
    score: Decimal | None = None
    note: str | None = None  # kept by the place, never shown to the applicant


@command("admissions.application.review", permission=DECIDE, audiences=MANAGE)
def application_review(ctx: Context, data: Review) -> dict[str, Any]:
    """Score an application and note what was seen; it is then under review."""
    with refusals():
        return shapes.application(applying.review(ctx, data.id, given_of(data)), staff=True)


@command("admissions.application.waitlist", permission=DECIDE, audiences=MANAGE)
def application_waitlist(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.application(applying.waitlist(ctx, data.id), staff=True)


@dataclass
class Offer:
    id: UUID
    expires_on: date | None = None  # after this day, the offer runs out


@command("admissions.application.offer", permission=DECIDE, audiences=MANAGE)
def application_offer(ctx: Context, data: Offer) -> dict[str, Any]:
    """Offer a place, if the intake has one left."""
    with refusals():
        return shapes.application(applying.offer(ctx, data.id, data.expires_on), staff=True)


@dataclass
class Reject:
    id: UUID
    reason: str = ""  # told to the applicant


@command("admissions.application.reject", permission=DECIDE, audiences=MANAGE)
def application_reject(ctx: Context, data: Reject) -> dict[str, Any]:
    with refusals():
        return shapes.application(applying.reject(ctx, data.id, data.reason), staff=True)


@dataclass
class Answer:
    id: UUID
    accept: bool = True


@command("admissions.application.answer", permission=DECIDE, audiences=MANAGE)
def application_answer(ctx: Context, data: Answer) -> dict[str, Any]:
    """Record the applicant's answer to an offer, given in person or on paper."""
    with refusals():
        return shapes.application(applying.answer(ctx, data.id, data.accept, as_staff=True), staff=True)


@command("admissions.application.admit", permission=DECIDE, audiences=MANAGE)
def application_admit(ctx: Context, data: One) -> dict[str, Any]:
    """Admit someone who accepted: where enrolment is installed, they become a student."""
    with refusals():
        return shapes.application(applying.admit(ctx, data.id), staff=True)


OPERATIONS = [intake_list, intake_show, intake_create, intake_update, intake_open, intake_close, intake_remove,
              application_list, application_show, application_review, application_waitlist, application_offer,
              application_reject, application_answer, application_admit]
