"""Running ballots in a place (``manage``): draft, open, close or call off, see the count and who voted. Never, in a
secret ballot, who chose what: nobody can."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import ballots
from ..application.ports import refusals, store
from ..domain import entities as e
from ..domain.errors import Rejected
from . import shapes

MANAGE = ["manage"]
READ, WRITE = "ballots.read", "ballots.manage"
PERMISSIONS = [READ, WRITE]


@dataclass
class Listing(Page):
    status: str = ""


@query("ballots.ballot.list", permission=READ, audiences=MANAGE)
def ballot_list(ctx: Context, data: Listing) -> dict[str, Any]:
    """The place's ballots, newest first."""
    with refusals():
        if data.status and data.status not in e.STATUSES:
            raise Rejected("status", "invalid_ballot_status")
    return page_of(ctx, lambda after, limit: store().ballots.page(
        ctx.container.id, after, limit, statuses=[data.status] if data.status else []), data,
        lambda b: shapes.ballot(b, staff=True))


@dataclass
class One:
    id: UUID


@query("ballots.ballot.show", permission=READ, audiences=MANAGE)
def ballot_show(ctx: Context, data: One) -> dict[str, Any]:
    """A ballot, with the count so far while it is open and the result once closed."""
    with refusals():
        return shapes.ballot(ballots.get(ctx, data.id), staff=True)


@dataclass
class Create:
    title: str
    description: str = ""
    kind: str = e.POLL  # poll, vote (Yes and No unless options are given) or election (options are people)
    options: list[dict[str, Any]] = field(default_factory=list)  # [{"label": "...", "person": uuid}]
    choice: str = e.ONE  # one, or many (up to ``most``)
    most: int = 1
    seats: int = 1  # how many options win
    secret: bool = True
    live: bool = False  # voters see the count while it is open
    voters: str = e.MEMBERS  # members, or listed (``people``)
    people: list[UUID] = field(default_factory=list)
    quorum: int = 0  # percent of those who may vote
    opens_at: datetime | None = None
    closes_at: datetime | None = None


def given_of(data: Any) -> dict[str, Any]:
    return {k: v for k, v in vars(data).items() if k != "id" and v is not None}


@command("ballots.ballot.create", permission=WRITE, audiences=MANAGE)
def ballot_create(ctx: Context, data: Create) -> dict[str, Any]:
    """Draft a ballot. It opens with ``ballots.ballot.open``."""
    with refusals():
        return shapes.ballot(ballots.create(ctx, vars(data)), staff=True)


@dataclass
class Update:
    id: UUID
    title: str | None = None
    description: str | None = None
    kind: str | None = None
    options: list[dict[str, Any]] | None = None
    choice: str | None = None
    most: int | None = None
    seats: int | None = None
    secret: bool | None = None
    live: bool | None = None
    voters: str | None = None
    people: list[UUID] | None = None
    quorum: int | None = None
    opens_at: datetime | None = None
    closes_at: datetime | None = None


@command("ballots.ballot.update", permission=WRITE, audiences=MANAGE)
def ballot_update(ctx: Context, data: Update) -> dict[str, Any]:
    """Change a draft."""
    with refusals():
        return shapes.ballot(ballots.update(ctx, data.id, given_of(data)), staff=True)


@command("ballots.ballot.open", permission=WRITE, audiences=MANAGE)
def ballot_open(ctx: Context, data: One) -> dict[str, Any]:
    """Open it now, or at its ``opens_at``. Who may vote is fixed when it opens."""
    with refusals():
        return shapes.ballot(ballots.open_(ctx, data.id), staff=True)


@command("ballots.ballot.close", permission=WRITE, audiences=MANAGE)
def ballot_close(ctx: Context, data: One) -> dict[str, Any]:
    """Close it now and count."""
    with refusals():
        return shapes.ballot(ballots.close(ctx, data.id), staff=True)


@dataclass
class Cancel:
    id: UUID
    reason: str


@command("ballots.ballot.cancel", permission=WRITE, audiences=MANAGE)
def ballot_cancel(ctx: Context, data: Cancel) -> dict[str, Any]:
    """Call it off, saying why. Nothing it counted stands."""
    with refusals():
        return shapes.ballot(ballots.cancel(ctx, data.id, data.reason), staff=True)


@dataclass
class Turnout(Page):
    id: UUID | None = None
    voted: bool | None = None


@query("ballots.ballot.turnout", permission=READ, audiences=MANAGE)
def ballot_turnout(ctx: Context, data: Turnout) -> dict[str, Any]:
    """Who may vote and whether they have: never what they chose."""
    with refusals():
        b = ballots.get(ctx, data.id)
    return page_of(ctx, lambda after, limit: store().electors.page(b.id, after, limit, voted=data.voted), data,
                   lambda x: {"id": x.id, "person": x.person_id, "voted_at": x.voted_at})


OPERATIONS = [ballot_list, ballot_show, ballot_create, ballot_update, ballot_open, ballot_close, ballot_cancel,
              ballot_turnout]
