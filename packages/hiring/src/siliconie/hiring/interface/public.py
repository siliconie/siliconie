"""What anyone may do: read a place's jobs and apply; and, signed in, follow their applications and answer offers."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Limit, Page, Unauthenticated, command, page_of, query

from ..application import applications as apps
from ..application import offers, openings
from ..application.ports import as_uuid, refusals, store
from ..domain import entities as e
from ..domain.errors import Refused
from . import shapes

LOOK = "hiring.public"
LOOK_LIMIT = (Limit(120, 60, per="address"),)
APPLY_LIMIT = (Limit(10, 3600, per="address"),)


@dataclass(kw_only=True)
class Jobs(Page):
    place: UUID


@query("hiring.jobs.list", permission=LOOK, anonymous=True, limits=LOOK_LIMIT)
def jobs_list(ctx: Context, data: Jobs) -> dict[str, Any]:
    """A place's open, public jobs."""
    out = page_of(ctx, lambda after, limit: store().openings.page(data.place, after, limit, status=e.OPEN,
                                                                  public=True), data, lambda o: o)
    return {**out, "items": [shapes.job(o) for o in out["items"] if openings.is_open(o)]}


@dataclass
class Job:
    id: UUID


@query("hiring.jobs.show", permission=LOOK, anonymous=True, limits=LOOK_LIMIT)
def jobs_show(ctx: Context, data: Job) -> dict[str, Any]:
    with refusals():
        o = store().openings.get(as_uuid(data.id, "id"))
        if o is None or not o.public or o.status == e.DRAFT:
            raise Refused("no_such_opening")
    return shapes.job(o)


@dataclass
class Apply:
    opening: UUID
    name: str = ""  # yours, unless signed in
    email: str = ""
    phone: str = ""
    links: list[str] | None = None  # a CV, a portfolio, a profile
    answers: list[str] | None = None  # to the opening's questions, in order
    cover_note: str = ""
    source: str = ""  # how you heard of it


@command("hiring.jobs.apply", permission=LOOK, anonymous=True, limits=APPLY_LIMIT)
def jobs_apply(ctx: Context, data: Apply) -> dict[str, Any]:
    """Apply to an open job. Signed in, you can follow it and answer an offer yourself."""
    given = {k: v for k, v in vars(data).items() if v not in (None, "") and k != "opening"}
    with refusals():
        a = apps.self_apply(ctx, data.opening, given)
    return {"id": a.id, "stage": a.stage, "status": a.status, "applied_at": a.applied_at}


def _signed_in(ctx: Context) -> None:
    if ctx.actor.anonymous or ctx.actor.system:
        raise Unauthenticated()


@query("hiring.mine.applications", permission=LOOK, anonymous=True)
def mine_applications(ctx: Context) -> dict[str, Any]:
    """Your applications everywhere, as you see them: stage, interviews and offers."""
    _signed_in(ctx)
    return {"items": [shapes.mine(a) for a in apps.mine(ctx.actor.id)]}


@dataclass
class Withdraw:
    id: UUID
    reason: str = ""


@command("hiring.mine.withdraw", permission=LOOK, anonymous=True)
def mine_withdraw(ctx: Context, data: Withdraw) -> dict[str, Any]:
    _signed_in(ctx)
    with refusals():
        return shapes.mine(apps.withdraw(ctx, data.id, data.reason))


@dataclass
class Answer:
    id: UUID
    accept: bool
    note: str = ""


@command("hiring.mine.answer", permission=LOOK, anonymous=True)
def mine_answer(ctx: Context, data: Answer) -> dict[str, Any]:
    """Accept or decline an offer made to you."""
    _signed_in(ctx)
    with refusals():
        return shapes.offer(offers.answer_mine(ctx, data.id, data.accept, data.note))


OPERATIONS = [jobs_list, jobs_show, jobs_apply, mine_applications, mine_withdraw, mine_answer]
