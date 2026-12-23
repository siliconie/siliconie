"""Voting (``member``): the ballots someone may vote in here, and their ballot paper."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import ballots
from ..application.ports import refusals, store
from ..domain import entities as e
from ..domain.errors import Refused
from . import shapes

MEMBER = ["member"]
VOTE = "ballots.vote"
PERMISSIONS = [VOTE]


@query("ballots.mine.list", permission=VOTE, audiences=MEMBER)
def mine_list(ctx: Context, data: Page) -> dict[str, Any]:
    """The ballots here that you may vote in, or could: open ones first by newest, and closed ones with results."""
    ids = store().electors.ballots_of(ctx.actor.id, ctx.container.id)
    return page_of(ctx, lambda after, limit: store().ballots.page(
        ctx.container.id, after, limit, statuses=[e.SCHEDULED, e.OPEN, e.CLOSED, e.CANCELLED], ids=ids), data,
        lambda b: shapes.ballot(b, person=ctx.actor.id))


@dataclass
class One:
    id: UUID


def _mine(ctx: Context, ballot_id: Any) -> e.Ballot:
    b = ballots.get(ctx, ballot_id)
    if b.status == e.DRAFT or not ballots.may_vote(b, ctx.actor.id):
        raise Refused("no_such_ballot")
    return b


@query("ballots.mine.show", permission=VOTE, audiences=MEMBER)
def mine_show(ctx: Context, data: One) -> dict[str, Any]:
    """A ballot you may vote in: its options, whether you voted, and the result once there is one to show."""
    with refusals():
        return shapes.ballot(_mine(ctx, data.id), person=ctx.actor.id)


@dataclass
class Vote:
    id: UUID
    options: list[UUID] = field(default_factory=list)


@command("ballots.ballot.vote", permission=VOTE, audiences=MEMBER)
def ballot_vote(ctx: Context, data: Vote) -> dict[str, Any]:
    """Cast your ballot paper. In a ballot that is not secret you may change it while voting is open."""
    with refusals():
        _mine(ctx, data.id)
        return shapes.ballot(ballots.vote(ctx, data.id, list(data.options)), person=ctx.actor.id)


OPERATIONS = [mine_list, mine_show, ballot_vote]
