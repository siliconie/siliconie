"""A person's own claims about themself, and what anyone signed in may see of a place (``member``)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, page_of, query

from ..application import claims
from ..application.ports import refusals, store
from . import shapes
from .claiming import Again, Filter, One, Submit, Upload, given_of

MEMBER = ["member"]
OWN = "verification.own"
PERMISSIONS = [OWN]


@query("verification.mine.list", permission=OWN, audiences=MEMBER)
def mine_list(ctx: Context, data: Filter) -> dict[str, Any]:
    return page_of(ctx, lambda after, limit: store().claims.page(
        after, limit, own=True, person=ctx.actor.id, statuses=[data.status] if data.status else [],
        kind=data.kind), data, shapes.claim)


@query("verification.mine.show", permission=OWN, audiences=MEMBER)
def mine_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.claim(claims.get(ctx, data.id, own=True), full=True)


@command("verification.mine.upload", permission=OWN, audiences=MEMBER)
def mine_upload(ctx: Context, data: Upload) -> dict[str, Any]:
    with refusals():
        made, upload = claims.upload(ctx, data.name, data.content_type, data.size, own=True)
    return {"file": made, "upload": upload}


@command("verification.mine.submit", permission=OWN, audiences=MEMBER)
def mine_submit(ctx: Context, data: Submit) -> dict[str, Any]:
    """Claim something about yourself, such as your national ID, for platform staff to verify."""
    with refusals():
        return shapes.claim(claims.submit(ctx, given_of(data), own=True), full=True)


@command("verification.mine.resubmit", permission=OWN, audiences=MEMBER)
def mine_resubmit(ctx: Context, data: Again) -> dict[str, Any]:
    with refusals():
        return shapes.claim(claims.resubmit(ctx, data.id, given_of(data), own=True), full=True)


@command("verification.mine.withdraw", permission=OWN, audiences=MEMBER)
def mine_withdraw(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.claim(claims.withdraw(ctx, data.id, own=True))


@query("verification.mine.standing", permission=OWN, audiences=MEMBER)
def mine_standing(ctx: Context) -> dict[str, Any]:
    return shapes.standing(claims.standing(person=ctx.actor.id))


@dataclass
class Place:
    place: UUID


@query("verification.place.show", permission=OWN, audiences=MEMBER)
def place_show(ctx: Context, data: Place) -> dict[str, Any]:
    """Which kinds a place has verified now, never what it claimed."""
    return shapes.standing(claims.standing(place=data.place))


OPERATIONS = [mine_list, mine_show, mine_upload, mine_submit, mine_resubmit, mine_withdraw, mine_standing, place_show]
