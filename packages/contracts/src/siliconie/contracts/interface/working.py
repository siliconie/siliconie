"""The contractor's side: the same operations twice, as ``contracts.work.*`` for a place's staff (``manage``) and as
``contracts.mine.*`` for a person as themself (``member``). Each has its own permission, so a member never acts for
the place."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, fields
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from siliconie.container.interface import api as containers

from ..application import changes, documents, working
from ..application.ports import CERTIFICATE, refusals
from ..domain.errors import Refused
from . import shapes

PLACE, MINE = "contracts.work", "contracts.mine"
PERMISSIONS = [PLACE, MINE]
OPERATIONS: list[Callable[..., Any]] = []


def _both(declare: Callable[..., Any], name: str) -> Callable[..., Any]:
    """Declare a handler that also takes ``own`` (working as oneself) for both."""

    def mark(handler: Callable[..., Any]) -> Callable[..., Any]:
        for permission, audience, own in ((PLACE, "manage", False), (MINE, "member", True)):
            OPERATIONS.append(_one(declare, f"{permission}.{name}", permission, audience, own, handler))
        return handler

    return mark


def _one(declare: Callable[..., Any], name: str, permission: str, audience: str, own: bool,
         handler: Callable[..., Any]) -> Callable[..., Any]:
    def run(ctx, data):  # noqa: ANN001, ANN202 - annotated below, with the handler's own input
        with refusals():
            return handler(ctx, data, own)

    run.__name__ = run.__qualname__ = name.replace(".", "_")
    run.__doc__ = handler.__doc__
    run.__annotations__ = {"ctx": Context, "data": handler.__globals__[handler.__annotations__["data"]],
                           "return": dict[str, Any]}
    return declare(name, permission=permission, audiences=[audience])(run)


@dataclass
class One:
    id: UUID


def _show(ctx: Context, contract_id: UUID, own: bool) -> dict[str, Any]:
    return shapes.outside(working.get(ctx, contract_id, own))


@_both(query, "list")
def listed(ctx: Context, data: Page, own: bool) -> dict[str, Any]:
    """Contracts sent to the contractor, the newest first, with who they are with."""
    return containers.with_names(page_of(ctx, lambda after, limit: working.listed(ctx, own, after, limit), data,
                                         shapes.brief), "place")


@_both(query, "show")
def show(ctx: Context, data: One, own: bool) -> dict[str, Any]:
    """A contract with its terms, the bill, changes, certificates, and where the money stands."""
    return _show(ctx, data.id, own)


@dataclass
class Answer:
    id: UUID
    accept: bool
    reason: str = ""  # needed to send it back


@_both(command, "answer")
def answer(ctx: Context, data: Answer, own: bool) -> dict[str, Any]:
    """Accept a contract, which fixes its terms, or send it back, saying why."""
    working.answer(ctx, data.id, data.accept, data.reason, own)
    return _show(ctx, data.id, own) if data.accept else {"id": data.id, "status": "sent_back"}


# -- changes --------------------------------------------------------------------------------------------------------
@dataclass
class OneChange:
    id: UUID  # the contract
    change: UUID


@_both(query, "change")
def change(ctx: Context, data: OneChange, own: bool) -> dict[str, Any]:
    """A change with the bill as it would be, at the agreed rates."""
    c = working.get(ctx, data.id, own)
    found = changes.get(c, data.change)
    if not working.sees_change(found):
        raise Refused("no_such_contract_change")
    return shapes.change(c, found)


@dataclass
class AnswerChange:
    id: UUID
    change: UUID
    agree: bool
    reason: str = ""  # needed to refuse


@_both(command, "answer_change")
def answer_change(ctx: Context, data: AnswerChange, own: bool) -> dict[str, Any]:
    """Agree to a change, or refuse it, saying why."""
    return shapes.outside(working.answer_change(ctx, data.id, data.change, data.agree, data.reason, own))


# -- claims ---------------------------------------------------------------------------------------------------------
@dataclass
class OneCertificate:
    id: UUID  # the contract
    certificate: UUID


@_both(query, "certificate")
def certificate(ctx: Context, data: OneCertificate, own: bool) -> dict[str, Any]:
    """A claim, or what was certified and paid."""
    return shapes.cert_outside(*working.certificate(ctx, data.id, data.certificate, own))


@_both(command, "claim")
def claim(ctx: Context, data: One, own: bool) -> dict[str, Any]:
    """Start claiming for work done, from where the last certificate ended."""
    return shapes.cert_outside(*working.claim(ctx, data.id, own))


@dataclass
class Upload:
    name: str
    content_type: str
    size: int


@_both(command, "upload")
def upload(ctx: Context, data: Upload, own: bool) -> dict[str, Any]:
    """Start uploading a document. Send the bytes to ``upload``, then name the file on the claim."""
    home = documents.home(None if own else ctx.container.id)
    file, target = documents.upload(ctx, home, CERTIFICATE, data.name, data.content_type, data.size)
    return {"file": file, "upload": target}


@dataclass
class SaveClaim:
    id: UUID
    certificate: UUID
    quantities: dict[str, Any] | None = None  # line -> done to date, not since last time
    note: str | None = None
    documents: list[UUID] | None = None  # every file it should have; those left out are deleted


@_both(command, "save_claim")
def save_claim(ctx: Context, data: SaveClaim, own: bool) -> dict[str, Any]:
    """Keep a claim, and see what it would come to."""
    given = {f.name: v for f in fields(data)
             if f.name not in ("id", "certificate") and (v := getattr(data, f.name)) is not None}
    return shapes.cert_outside(*working.save(ctx, data.id, data.certificate, given, own))


@_both(command, "submit_claim")
def submit_claim(ctx: Context, data: OneCertificate, own: bool) -> dict[str, Any]:
    """Hand the claim in to be valued."""
    return shapes.cert_outside(*working.submit(ctx, data.id, data.certificate, own))


@_both(command, "remove_claim")
def remove_claim(ctx: Context, data: OneCertificate, own: bool) -> dict[str, Any]:
    """Drop a claim not handed in."""
    working.remove(ctx, data.id, data.certificate, own)
    return {"removed": True}
