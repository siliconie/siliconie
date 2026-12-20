"""Proposals in a place (``manage``). Those of repositories that their own package manages are not here."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, allowed, command, page_of, query

from siliconie.versions.interface import api as versions

from ..application import deciding, proposing
from ..application.ports import refusals, store
from ..domain import entities as e
from ..domain.errors import Refused
from . import shapes

STAFF = ["manage"]
READ, PROPOSE, REVIEW, ACCEPT = "proposals.read", "proposals.propose", "proposals.review", "proposals.accept"
PERMISSIONS = [READ, PROPOSE, REVIEW, ACCEPT]


def _seen(ctx: Context, proposal_id: UUID) -> e.Proposal:
    """One the caller may know of: a draft is its author's, and those' who decide."""
    found = proposing.get(ctx, proposal_id)
    versions.general(ctx, found.repository_id)
    if found.sent_at is None and (ctx.actor.id is None or found.author_id != ctx.actor.id) and not allowed(
            ctx, ACCEPT):
        raise Refused("no_such_proposal")
    return found


# -- reading --------------------------------------------------------------------------------------------------------
@dataclass
class Filter(Page):
    repository: UUID | None = None  # none for the whole place
    status: str = "live"  # drafts, sent and returned ones; or one status; empty for all
    mine: bool = False


@query("proposals.list", permission=READ, audiences=STAFF)
def listing(ctx: Context, data: Filter) -> dict[str, Any]:
    """Newest first. Other people's drafts are left out, except for those who decide."""
    with refusals():
        return page_of(ctx, lambda after, limit: proposing.listed(
            ctx, data.repository, data.status, data.mine, allowed(ctx, ACCEPT), after, limit), data, shapes.proposal)


@dataclass
class One:
    id: UUID


@query("proposals.show", permission=READ, audiences=STAFF)
def show(ctx: Context, data: One) -> dict[str, Any]:
    """With both branches, its reviews and what was taken so far. Compare with ``proposals.preview``."""
    with refusals():
        return shapes.full(ctx, _seen(ctx, data.id))


@dataclass
class Look:
    id: UUID
    items: list[UUID] | None = None  # only the changes to these; none for all
    settled: list[Any] = field(default_factory=list)


@query("proposals.preview", permission=READ, audiences=STAFF)
def preview(ctx: Context, data: Look) -> dict[str, Any]:
    """What accepting it would do to the target, and what is to be settled: see ``merging.preview``."""
    with refusals():
        return deciding.preview(ctx, _seen(ctx, data.id).id, items=data.items, settled=data.settled)


@dataclass
class LookItem(Look):
    item: UUID = field(kw_only=True)


@query("proposals.item.show", permission=READ, audiences=STAFF)
def item_show(ctx: Context, data: LookItem) -> dict[str, Any]:
    """What one item would say once accepted; null when it would be gone."""
    with refusals():
        return {"item": deciding.preview_item(ctx, _seen(ctx, data.id).id, data.item, items=data.items,
                                              settled=data.settled)}


@dataclass
class CreditFilter(Page):
    repository: UUID = field(kw_only=True)
    revision: UUID | None = None


@query("proposals.credit.list", permission=READ, audiences=STAFF)
def credit_list(ctx: Context, data: CreditFilter) -> dict[str, Any]:
    """Who had a part in the revisions that came from proposals: ``author``, ``reviewer`` or ``acceptor``."""
    with refusals():
        key = versions.general(ctx, data.repository)["id"]
        return page_of(ctx, lambda after, limit: store().credits.of(key, data.revision, after, limit), data,
                       shapes.credit)


# -- the author ------------------------------------------------------------------------------------------------------
@dataclass
class Create:
    repository: UUID
    title: str
    description: str = ""
    source: UUID | None = None  # a branch with the work; none to start one from the target
    target: UUID | None = None  # none for the main branch


@command("proposals.create", permission=PROPOSE, audiences=STAFF)
def create(ctx: Context, data: Create) -> dict[str, Any]:
    """A draft. Save work to it with ``proposals.save`` and then send it."""
    with refusals():
        key = versions.general(ctx, data.repository)["id"]
        return shapes.full(ctx, proposing.create(ctx, key, data.title, data.description, source=data.source,
                                                 target=data.target, any_branch=allowed(ctx, "versions.manage")))


@dataclass
class Update:
    id: UUID
    title: str | None = None
    description: str | None = None


@command("proposals.update", permission=PROPOSE, audiences=STAFF)
def update(ctx: Context, data: Update) -> dict[str, Any]:
    given = {k: getattr(data, k) for k in ("title", "description") if getattr(data, k) is not None}
    with refusals():
        return shapes.proposal(proposing.change(ctx, _seen(ctx, data.id).id, given))


@dataclass
class Save:
    id: UUID
    changes: list[Any]
    seen: UUID  # the work's latest revision when the author looked
    message: str = ""


@command("proposals.save", permission=PROPOSE, audiences=STAFF)
def save(ctx: Context, data: Save) -> dict[str, Any]:
    """Save to one's own proposal; ``versions.save`` says what ``changes`` are. This needs no right to save
    elsewhere."""
    with refusals():
        return proposing.save(ctx, _seen(ctx, data.id).id, data.changes, data.seen, data.message)


@query("proposals.behind", permission=PROPOSE, audiences=STAFF)
def behind(ctx: Context, data: Look) -> dict[str, Any]:
    """What ``proposals.catch_up`` would do. In the answer ``source`` is the branch the proposal is for."""
    with refusals():
        return proposing.behind(ctx, _seen(ctx, data.id).id, items=data.items, settled=data.settled)


@dataclass
class Merge(Look):
    source_seen: UUID = field(kw_only=True)  # each branch's latest revision, as the preview answered them
    target_seen: UUID = field(kw_only=True)


@command("proposals.catch_up", permission=PROPOSE, audiences=STAFF)
def catch_up(ctx: Context, data: Merge) -> dict[str, Any]:
    """Bring what the target got since into one's own proposal, so its author settles what both changed."""
    with refusals():
        return {"revision": proposing.catch_up(ctx, _seen(ctx, data.id).id, items=data.items, settled=data.settled,
                                               source_seen=data.source_seen, target_seen=data.target_seen)}


@command("proposals.send", permission=PROPOSE, audiences=STAFF)
def send(ctx: Context, data: One) -> dict[str, Any]:
    """Ask for it to be taken in. Send it again after changes were asked for, or when the work changed since."""
    with refusals():
        return shapes.full(ctx, proposing.send(ctx, _seen(ctx, data.id).id))


@command("proposals.withdraw", permission=PROPOSE, audiences=STAFF)
def withdraw(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.proposal(deciding.withdraw(ctx, _seen(ctx, data.id).id))


# -- reviewing and deciding ------------------------------------------------------------------------------------------
@dataclass
class Review:
    id: UUID
    verdict: str  # good or changes
    seen: UUID  # the work's latest revision when the reviewer looked
    note: str = ""  # what should change


@command("proposals.review", permission=REVIEW, audiences=STAFF)
def review(ctx: Context, data: Review) -> dict[str, Any]:
    """``good``, or ``changes`` to send it back. Nobody reviews work they had a part in."""
    with refusals():
        return shapes.full(ctx, deciding.review(ctx, _seen(ctx, data.id).id, data.verdict, data.note, data.seen))


@dataclass
class Accept(Merge):
    note: str = ""
    finish: bool = False  # what is left out is not wanted; needs a note


@command("proposals.accept", permission=ACCEPT, audiences=STAFF)
def accept(ctx: Context, data: Accept) -> dict[str, Any]:
    """Take the work into the target, all or only ``items``. The rest stays open, unless ``finish`` says it is not
    wanted. A protected target takes a manager."""
    with refusals():
        p, made = deciding.accept(ctx, _seen(ctx, data.id).id, source_seen=data.source_seen,
                                  target_seen=data.target_seen, items=data.items, settled=data.settled,
                                  note=data.note, finish=data.finish, manager=allowed(ctx, "versions.manage"))
        return {"proposal": shapes.full(ctx, p), "revision": made}


@dataclass
class Refuse:
    id: UUID
    note: str  # why, for the author


@command("proposals.refuse", permission=ACCEPT, audiences=STAFF)
def refuse(ctx: Context, data: Refuse) -> dict[str, Any]:
    with refusals():
        return shapes.proposal(deciding.refuse(ctx, _seen(ctx, data.id).id, data.note))


@dataclass
class Replace:
    id: UUID
    by: UUID  # the proposal that does it instead
    note: str = ""


@command("proposals.replace", permission=ACCEPT, audiences=STAFF)
def replace(ctx: Context, data: Replace) -> dict[str, Any]:
    with refusals():
        return shapes.proposal(deciding.replace(ctx, _seen(ctx, data.id).id, _seen(ctx, data.by).id, data.note))


OPERATIONS = [listing, show, preview, item_show, credit_list, create, update, save, behind, catch_up, send, withdraw,
              review, accept, refuse, replace]
