"""Every private link into a place, for those who look after it (``manage``)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, query

from ..application import sharing
from ..application.ports import now, refusals
from . import shapes
from .member import listed

STAFF = ["manage"]
MANAGE = "sharing.manage"
PERMISSIONS = [MANAGE]


@dataclass
class Filter(Page):
    status: str = ""  # live, ended or revoked; empty for all


@query("sharing.place.list", permission=MANAGE, audiences=STAFF)
def place_list(ctx: Context, data: Filter) -> dict[str, Any]:
    """Every private link to things of this place, whoever made them, and how often each was opened."""
    return listed(ctx, data, lambda after, limit: sharing.in_place(ctx, data.status, after, limit))


@dataclass
class One:
    id: UUID


@command("sharing.place.revoke", permission=MANAGE, audiences=STAFF)
def place_revoke(ctx: Context, data: One) -> dict[str, Any]:
    """Take back any private link into this place. It stops working at once, for good."""
    with refusals():
        return shapes.share(sharing.revoke(ctx, data.id, place=True), now())


OPERATIONS = [place_list, place_revoke]
