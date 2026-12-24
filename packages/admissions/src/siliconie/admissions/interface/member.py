"""Applying, for anyone signed in (``member``): the place's open intakes, sending an application, and answering
an offer."""
from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import applying, intakes
from ..application.ports import refusals, store
from ..domain import entities as e
from . import shapes

MEMBER = ["member"]
APPLY = "admissions.apply"
PERMISSIONS = [APPLY]


def given_of(data: Any, leave: tuple[str, ...] = ("id",)) -> dict[str, Any]:
    return {f.name: v for f in fields(data) if f.name not in leave and (v := getattr(data, f.name)) is not None}


@dataclass
class Nothing:
    pass


@query("admissions.open", permission=APPLY, audiences=MEMBER)
def open_intakes(ctx: Context, data: Nothing) -> dict[str, Any]:
    """The intakes here that take applications today."""
    today = date.today()
    return {"items": [shapes.public_intake(i, today) for i in store().intakes.of(ctx.container.id,
                                                                                 statuses=[e.OPEN])
                      if intakes.taking(i, today)]}


@dataclass
class Details:
    name: str | None = None  # the one who would study
    date_of_birth: date | None = None
    sex: str | None = None  # female, male
    email: str | None = None
    phone: str | None = None
    previous_school: str | None = None
    guardian_name: str | None = None
    guardian_relation: str | None = None
    guardian_phone: str | None = None
    guardian_email: str | None = None
    statement: str | None = None


@dataclass(kw_only=True)
class Apply(Details):
    intake: UUID
    for_self: bool = False  # applying for oneself, not for a child


@command("admissions.application.send", permission=APPLY, audiences=MEMBER)
def send(ctx: Context, data: Apply) -> dict[str, Any]:
    """Apply to an intake, for oneself or for a child. Give at least an email or phone to be reached on."""
    with refusals():
        return shapes.application(applying.apply(ctx, data.intake, given_of(data, ("intake",))), staff=False)


@query("admissions.mine", permission=APPLY, audiences=MEMBER)
def mine(ctx: Context, data: Nothing) -> dict[str, Any]:
    """The applications someone sent here."""
    return {"items": [shapes.application(a, staff=False) for a in store().applications.sent_by(
        ctx.actor.id, ctx.container.id)]}


@dataclass
class One:
    id: UUID


@query("admissions.mine.show", permission=APPLY, audiences=MEMBER)
def mine_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.application(applying.own(ctx, data.id), staff=False)


@dataclass(kw_only=True)
class Amend(Details):
    id: UUID


@command("admissions.mine.amend", permission=APPLY, audiences=MEMBER)
def mine_amend(ctx: Context, data: Amend) -> dict[str, Any]:
    """Correct the details while nothing is decided."""
    with refusals():
        return shapes.application(applying.amend(ctx, data.id, given_of(data)), staff=False)


@dataclass
class Answer:
    id: UUID
    accept: bool = True


@command("admissions.mine.answer", permission=APPLY, audiences=MEMBER)
def mine_answer(ctx: Context, data: Answer) -> dict[str, Any]:
    """Take up or turn down an offered place."""
    with refusals():
        return shapes.application(applying.answer(ctx, data.id, data.accept), staff=False)


@command("admissions.mine.withdraw", permission=APPLY, audiences=MEMBER)
def mine_withdraw(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.application(applying.withdraw(ctx, data.id), staff=False)


OPERATIONS = [open_intakes, send, mine, mine_show, mine_amend, mine_answer, mine_withdraw]
