"""A place's own claims, for the people who run it (``manage``)."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, command, page_of, query

from ..application import claims
from ..application.ports import refusals, store
from . import shapes
from .claiming import Again, Filter, One, Submit, Upload, given_of

MANAGE = ["manage"]
READ, WRITE = "verification.read", "verification.manage"
PERMISSIONS = [READ, WRITE]


@query("verification.claim.list", permission=READ, audiences=MANAGE)
def claim_list(ctx: Context, data: Filter) -> dict[str, Any]:
    """The place's claims, newest first."""
    out = page_of(ctx, lambda after, limit: store().claims.page(
        after, limit, place=ctx.container.id, own=False, statuses=[data.status] if data.status else [],
        kind=data.kind), data, shapes.claim)
    return out


@query("verification.claim.show", permission=READ, audiences=MANAGE)
def claim_show(ctx: Context, data: One) -> dict[str, Any]:
    """A claim with its details, the checks made and its evidence."""
    with refusals():
        return shapes.claim(claims.get(ctx, data.id, own=False), full=True)


@command("verification.claim.upload", permission=WRITE, audiences=MANAGE)
def claim_upload(ctx: Context, data: Upload) -> dict[str, Any]:
    """Start uploading an evidence file: put its bytes at the answer's address, then name it in a claim."""
    with refusals():
        made, upload = claims.upload(ctx, data.name, data.content_type, data.size, own=False)
    return {"file": made, "upload": upload}


@command("verification.claim.submit", permission=WRITE, audiences=MANAGE)
def claim_submit(ctx: Context, data: Submit) -> dict[str, Any]:
    """Claim something about the place for platform staff to verify."""
    with refusals():
        return shapes.claim(claims.submit(ctx, given_of(data), own=False), full=True)


@command("verification.claim.resubmit", permission=WRITE, audiences=MANAGE)
def claim_resubmit(ctx: Context, data: Again) -> dict[str, Any]:
    """Add evidence or change the details of a waiting claim, or send a rejected one back."""
    with refusals():
        return shapes.claim(claims.resubmit(ctx, data.id, given_of(data), own=False), full=True)


@command("verification.claim.withdraw", permission=WRITE, audiences=MANAGE)
def claim_withdraw(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.claim(claims.withdraw(ctx, data.id, own=False))


@query("verification.standing.show", permission=READ, audiences=MANAGE)
def standing_show(ctx: Context) -> dict[str, Any]:
    """What this place has verified now."""
    return shapes.standing(claims.standing(place=ctx.container.id))


OPERATIONS = [claim_list, claim_show, claim_upload, claim_submit, claim_resubmit, claim_withdraw, standing_show]
