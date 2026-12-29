"""Bidding: the same operations twice, as ``tender.bid.*`` for a place's staff (``manage``) and as ``tender.mine.*``
for a person bidding as themself (``member``). Each has its own permission, so a member never acts for the place."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, fields
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Limit, Page, command, page_of, query

from ..application import bidding, documents
from ..application.ports import BID, refusals, store
from ..domain import entities as e
from . import shapes

PLACE, MINE = "tender.bid", "tender.mine"
PERMISSIONS = [PLACE, MINE]
OPERATIONS: list[Callable[..., Any]] = []


def _both(declare: Callable[..., Any], name: str, **extra: Any) -> Callable[..., Any]:
    """Declare a handler that also takes ``own`` (bidding as oneself) for both."""

    def mark(handler: Callable[..., Any]) -> Callable[..., Any]:
        for permission, audience, own in ((PLACE, "manage", False), (MINE, "member", True)):
            OPERATIONS.append(_one(declare, f"{permission}.{name}", permission, audience, own, handler, extra))
        return handler

    return mark


def _one(declare: Callable[..., Any], name: str, permission: str, audience: str, own: bool,
         handler: Callable[..., Any], extra: dict[str, Any]) -> Callable[..., Any]:
    def run(ctx, data):  # noqa: ANN001, ANN202 - annotated below, with the handler's own input
        with refusals():
            return handler(ctx, data, own)

    run.__name__ = run.__qualname__ = name.replace(".", "_")
    run.__doc__ = handler.__doc__
    run.__annotations__ = {"ctx": Context, "data": handler.__globals__[handler.__annotations__["data"]],
                           "return": dict[str, Any]}
    return declare(name, permission=permission, audiences=[audience], **extra)(run)


@dataclass
class One:
    id: UUID


def _show(ctx: Context, found: tuple[e.Tender, e.Bid], own: bool) -> dict[str, Any]:
    return shapes.own(ctx, *found, own)


@_both(query, "invitations")
def invitations(ctx: Context, data: Page, own: bool) -> dict[str, Any]:
    """Open tenders the bidder is invited to."""
    return shapes.page(page_of(ctx, lambda after, limit: bidding.invited(ctx, own, after, limit), data,
                               shapes.brief))


@_both(query, "tender")
def tender(ctx: Context, data: One, own: bool) -> dict[str, Any]:
    """A tender as bidders see it: public, or one they are invited to."""
    return shapes.outside(ctx, bidding.visible(ctx, data.id, own))


@dataclass
class Ask:
    id: UUID  # the tender
    text: str


@_both(command, "ask", limits=(Limit(20, 3600),))
def ask(ctx: Context, data: Ask, own: bool) -> dict[str, Any]:
    """Ask the buyer something. Every bidder sees the answer; nobody is told who asked."""
    return {"id": bidding.ask(ctx, data.id, data.text, own).id}


@_both(query, "list")
def listed(ctx: Context, data: Page, own: bool) -> dict[str, Any]:
    """The bidder's bids, the newest first."""
    def shape(b: e.Bid) -> dict[str, Any]:
        found = store().tenders.get(b.tender_id)
        assert found is not None
        return shapes.own_brief(found, b)

    return page_of(ctx, lambda after, limit: bidding.listed(ctx, own, after, limit), data, shape)


@_both(query, "show")
def show(ctx: Context, data: One, own: bool) -> dict[str, Any]:
    """A bid, with how the bidder stands on the credentials the tender needs."""
    return _show(ctx, bidding.get(ctx, data.id, own), own)


@_both(command, "start")
def start(ctx: Context, data: One, own: bool) -> dict[str, Any]:
    """Start a bid. ``id`` is the tender's."""
    return _show(ctx, bidding.start(ctx, data.id, own), own)


@dataclass
class Upload:
    name: str
    content_type: str
    size: int


@_both(command, "upload")
def upload(ctx: Context, data: Upload, own: bool) -> dict[str, Any]:
    """Start uploading a document. Send the bytes to ``upload``, then name the file on the bid."""
    home = documents.home(None if own else ctx.container.id)
    file, target = documents.upload(ctx, home, BID, data.name, data.content_type, data.size)
    return {"file": file, "upload": target}


@dataclass
class Save:
    id: UUID
    lines: list[Any] | None = None  # every rate: {"line", "rate", "specs", "note", "lead_days"}
    note: str | None = None
    security: str | None = None  # the bid security given: who issued it, its number
    security_amount: str | None = None  # at least what the tender asks, in its currency; empty text clears it
    documents: list[UUID] | None = None  # every file it should have; those left out are deleted


@_both(command, "save")
def save(ctx: Context, data: Save, own: bool) -> dict[str, Any]:
    """Keep a draft."""
    given = {f.name: v for f in fields(data) if f.name != "id" and (v := getattr(data, f.name)) is not None}
    return _show(ctx, bidding.save(ctx, data.id, given, own), own)


@_both(command, "submit")
def submit(ctx: Context, data: One, own: bool) -> dict[str, Any]:
    """Seal the bid, and hand over the credentials the tender needs. Nobody at the buyer's sees it before the
    deadline has passed."""
    return _show(ctx, bidding.submit(ctx, data.id, own), own)


@_both(command, "reopen")
def reopen(ctx: Context, data: One, own: bool) -> dict[str, Any]:
    """Take a submitted bid back to change it. It counts only if it is submitted again before the deadline."""
    return _show(ctx, bidding.reopen(ctx, data.id, own), own)


@_both(command, "withdraw")
def withdraw(ctx: Context, data: One, own: bool) -> dict[str, Any]:
    """Not bid after all, before the deadline."""
    bidding.withdraw(ctx, data.id, own)
    return {"withdrawn": True}


@dataclass
class Improve:
    id: UUID
    lines: list[Any]  # the rates that change: {"line", "rate"}
    note: str = ""


@_both(command, "improve")
def improve(ctx: Context, data: Improve, own: bool) -> dict[str, Any]:
    """Give a lower price, when the buyer asked for one."""
    return _show(ctx, bidding.improve(ctx, data.id, data.lines, data.note, own), own)


@dataclass
class Answer:
    id: UUID
    accept: bool
    reason: str = ""  # needed to decline


@_both(command, "answer")
def answer(ctx: Context, data: Answer, own: bool) -> dict[str, Any]:
    """Accept what was awarded, or decline it."""
    return _show(ctx, bidding.answer(ctx, data.id, data.accept, data.reason, own), own)
