"""Shares for everyone signed in (``member``). Who may share a thing is up to the package that owns it."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Limit, Page, command, page_of, query

from ..application import sharing
from ..application.ports import now, refusals
from . import api, shapes

MEMBER = ["member"]
USE = "sharing.use"
PERMISSIONS = [USE]
MAKING = (Limit(30, 60, per="actor"), Limit(300, 3600, per="actor"))


def listed(ctx: Context, page: Page, fetch: Any) -> dict[str, Any]:
    with refusals():
        out = page_of(ctx, fetch, page)
        told, at = sharing.about(ctx, [(x.subject_type, x.subject_id) for x in out["items"]]), now()
        return {**out, "items": [shapes.share(x, at, told) for x in out["items"]]}


@dataclass
class Of(Page):
    type: str = ""
    id: str = ""
    status: str = ""  # live, ended or revoked; empty for all


@query("sharing.list", permission=USE, audiences=MEMBER)
def listing(ctx: Context, data: Of) -> dict[str, Any]:
    """The private links to a thing you may share, whoever made them. Their tokens are not kept."""
    return listed(ctx, data, lambda after, limit: sharing.of(ctx, data.type, data.id, data.status, after, limit))


@dataclass
class Mine(Page):
    status: str = ""


@query("sharing.mine", permission=USE, audiences=MEMBER)
def mine(ctx: Context, data: Mine) -> dict[str, Any]:
    """The private links you made in this place."""
    return listed(ctx, data, lambda after, limit: sharing.mine(ctx, data.status, after, limit))


@dataclass
class Create:
    type: str
    id: str
    ends_at: datetime | None = None  # after 30 days unless you say; its place sets how late it may be
    note: str = ""  # who it is for; the holder does not see it
    sign_in: bool = False  # only people who are signed in may open it
    options: dict[str, Any] = field(default_factory=dict)  # what to show, as the thing's package describes


@command("sharing.create", permission=USE, audiences=MEMBER, limits=MAKING)
def create(ctx: Context, data: Create) -> dict[str, Any]:
    """Make a private link to a thing of this place. Whoever holds it can see that one thing until it ends. ``token``
    and ``url`` are shown only now. ``url`` is empty where the place has not said where its shared page is."""
    return api.create(ctx, data.type, data.id, ends_at=data.ends_at, note=data.note, sign_in=data.sign_in,
                      options=data.options)


@dataclass
class Change:
    id: UUID
    ends_at: datetime | None = None
    note: str | None = None
    sign_in: bool | None = None


@command("sharing.change", permission=USE, audiences=MEMBER)
def change(ctx: Context, data: Change) -> dict[str, Any]:
    """Change when it ends, its note, or whether people must sign in. The link stays the same; one that ended works
    again."""
    given = {k: getattr(data, k) for k in ("ends_at", "note", "sign_in") if getattr(data, k) is not None}
    with refusals():
        return shapes.share(sharing.change(ctx, data.id, given), now())


@dataclass
class One:
    id: UUID


@command("sharing.revoke", permission=USE, audiences=MEMBER)
def revoke(ctx: Context, data: One) -> dict[str, Any]:
    """Take a private link back. It stops working at once, for good."""
    with refusals():
        return shapes.share(sharing.revoke(ctx, data.id), now())


OPERATIONS = [listing, mine, create, change, revoke]
