"""Forks in a place (``manage``). Repositories that their own package manages are not here."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, allowed, command, page_of, query

from siliconie.versions.interface import api as versions

from ..application import copying, offering, returning
from ..application.ports import refusals, store
from ..domain.entities import Fork
from ..domain.errors import Refused
from ..domain.licences import LICENCES
from . import shapes

STAFF = ["manage"]
READ, COPY, OFFER = "forks.read", "forks.copy", "forks.offer"
PERMISSIONS = [READ, COPY, OFFER]


def _own(ctx: Context, repository_id: UUID) -> Fork:
    versions.general(ctx, repository_id)
    return copying.get(ctx, repository_id)


def _original(ctx: Context, repository_id: UUID) -> offering.Original:
    found = offering.reach(ctx, repository_id)
    kind = versions.kind(found.repository["kind"])
    if kind is None or kind["managed"]:
        raise Refused("no_such_original")
    return found


# -- offering ---------------------------------------------------------------------------------------------------------
@query("forks.licence.list", permission=READ, audiences=STAFF)
def licence_list(ctx: Context) -> dict[str, Any]:
    """Short summaries, not legal advice. ``own`` is the owner's own terms, written in the offer's note."""
    return {"items": [shapes.licence(x) for x in LICENCES.values()]}


@dataclass
class One:
    repository: UUID


@query("forks.offer.show", permission=READ, audiences=STAFF)
def offer_show(ctx: Context, data: One) -> dict[str, Any]:
    """Who outside this place may copy a repository, its licence, and how many copies there are."""
    with refusals():
        return shapes.offer(offering.offer_of(ctx, versions.general(ctx, data.repository)["id"]))


@dataclass
class SetOffer:
    repository: UUID
    who: str  # nobody, readers (who may read it here) or everyone
    licence: str
    note: str = ""
    attribution: str = ""
    returns: bool = True


@command("forks.offer.set", permission=OFFER, audiences=STAFF)
def offer_set(ctx: Context, data: SetOffer) -> dict[str, Any]:
    """People of this place may always copy it here. Copies that were made stay when the offer ends, without
    further updates."""
    with refusals():
        return shapes.offer(offering.set_offer(
            ctx, versions.general(ctx, data.repository)["id"], who=data.who, licence=data.licence, note=data.note,
            attribution=data.attribution, returns=data.returns))


# -- copying ----------------------------------------------------------------------------------------------------------
@query("forks.original.show", permission=COPY, audiences=STAFF)
def original_show(ctx: Context, data: One) -> dict[str, Any]:
    """A repository one may copy here, of this place or another: what it is and on what terms."""
    with refusals():
        return shapes.original(_original(ctx, data.repository))


@dataclass
class MakeCopy:
    repository: UUID  # the original
    title: str = ""
    licence: str = ""  # for the copy; none to keep the original's
    at: UUID | None = None  # a revision its main branch went through; none for the latest


@command("forks.copy", permission=COPY, audiences=STAFF)
def copy(ctx: Context, data: MakeCopy) -> dict[str, Any]:
    """A new repository here, with the original's items and files. It starts offered to nobody."""
    with refusals():
        key = _original(ctx, data.repository).repository["id"]
        return shapes.full(copying.copy(ctx, key, title=data.title, licence=data.licence, at=data.at))


@query("forks.list", permission=READ, audiences=STAFF)
def listing(ctx: Context, data: Page) -> dict[str, Any]:
    """This place's copies, newest first."""
    with refusals():
        return page_of(ctx, lambda after, limit: copying.listed(ctx, after, limit), data, shapes.fork)


@query("forks.show", permission=READ, audiences=STAFF)
def show(ctx: Context, data: One) -> dict[str, Any]:
    """Where a copy came from, whose work it stands on, and what was last fetched."""
    with refusals():
        return shapes.full(_own(ctx, data.repository))


# -- updates ----------------------------------------------------------------------------------------------------------
@query("forks.news", permission=READ, audiences=STAFF)
def news(ctx: Context, data: One) -> dict[str, Any]:
    """What the original got since it was last fetched; null for nothing."""
    with refusals():
        return {"changes": copying.news(ctx, _own(ctx, data.repository).id)}


@command("forks.fetch", permission=COPY, audiences=STAFF)
def fetch(ctx: Context, data: One) -> dict[str, Any]:
    """Bring in the original as it is now, on its own branch beside the copy's. Then look with ``forks.preview``."""
    with refusals():
        return shapes.full(copying.fetch(ctx, _own(ctx, data.repository).id))


@dataclass
class Look:
    repository: UUID
    items: list[UUID] | None = None  # only the changes to these; none for all
    settled: list[Any] = field(default_factory=list)


@query("forks.preview", permission=READ, audiences=STAFF)
def preview(ctx: Context, data: Look) -> dict[str, Any]:
    """What taking in the original, as last fetched, would do to the copy: see ``merging.preview``."""
    with refusals():
        return copying.preview(ctx, _own(ctx, data.repository).id, items=data.items, settled=data.settled)


@dataclass
class Update(Look):
    source_seen: UUID = field(kw_only=True)  # as the preview answered them
    target_seen: UUID = field(kw_only=True)


@command("forks.update", permission=COPY, audiences=STAFF)
def update(ctx: Context, data: Update) -> dict[str, Any]:
    """Take it in, all or only some ``items``. A protected main branch takes a manager."""
    with refusals():
        return {"revision": copying.update(
            ctx, _own(ctx, data.repository).id, manager=allowed(ctx, "versions.manage"), items=data.items,
            settled=data.settled, source_seen=data.source_seen, target_seen=data.target_seen)}


# -- sending back -----------------------------------------------------------------------------------------------------
@query("forks.changes", permission=READ, audiences=STAFF)
def changes(ctx: Context, data: One) -> dict[str, Any]:
    """What the copy has that the original does not: what ``forks.send`` would send."""
    with refusals():
        return returning.changes(ctx, _own(ctx, data.repository).id)


@dataclass
class Send:
    repository: UUID
    title: str
    seen: UUID  # the copy's latest revision when the person looked
    description: str = ""
    items: list[UUID] | None = None  # only the changes to these; none for all


@command("forks.send", permission=COPY, audiences=STAFF)
def send(ctx: Context, data: Send) -> dict[str, Any]:
    """Propose the copy's changes to the original, in one's own name. Sending again while the last ones are still
    being looked at replaces them."""
    with refusals():
        key = _own(ctx, data.repository).id
        made = returning.send(ctx, key, data.title, data.description, seen=data.seen, items=data.items)
        return next(shapes.sent(x, p) for x, p in returning.listed(ctx, key) if x.id == made.id)


@query("forks.sent.list", permission=READ, audiences=STAFF)
def sent_list(ctx: Context, data: One) -> dict[str, Any]:
    """What was sent to the original, newest first, how it stands and what was said about it."""
    with refusals():
        return {"items": [shapes.sent(x, p) for x, p in returning.listed(ctx, _own(ctx, data.repository).id)]}


@dataclass
class OneSent:
    id: UUID


@command("forks.sent.withdraw", permission=COPY, audiences=STAFF)
def sent_withdraw(ctx: Context, data: OneSent) -> dict[str, Any]:
    with refusals():
        found = store().sents.get(data.id)
        if found is None:
            raise Refused("no_such_sent")
        _own(ctx, found.fork_id)
        returning.withdraw(ctx, data.id)
    return {"withdrawn": True}


OPERATIONS = [licence_list, offer_show, offer_set, original_show, copy, listing, show, news, fetch, preview, update,
              changes, send, sent_list, sent_withdraw]
