"""Claims for a place's staff (``manage``): claims against the place, decided; and claims it filed itself."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import filing
from ..application.ports import store
from . import shapes

MANAGE = ["manage"]
READ = "claims.read"
DECIDE = "claims.decide"
FILE = "claims.file"
PERMISSIONS = [READ, DECIDE, FILE]
PLACES = ("against", "for_place")  # the places named beside their ids in each answer


@dataclass
class Listing(Page):
    status: str = ""  # open, approved or rejected


@query("claims.claim.list", permission=READ, audiences=MANAGE)
def claim_list(ctx: Context, data: Listing) -> dict[str, Any]:
    """Claims against the place, newest first, or those in one state."""
    found = page_of(ctx, lambda after, limit: store().claims.against(ctx.container.id, data.status, after, limit),
                    data, shapes.claim)
    return shapes.named(found, *PLACES)


@dataclass
class ById:
    id: UUID


@query("claims.claim.show", permission=READ, audiences=MANAGE)
def claim_show(ctx: Context, data: ById) -> dict[str, Any]:
    """A claim against the place, with a short-lived link to each piece of evidence."""
    c = filing.get(data.id, place=ctx.container.id)
    found = {**shapes.claim(c), "evidence": filing.evidence(c)}
    return shapes.named(found, *PLACES)


@dataclass
class Decide:
    id: UUID
    approve: bool
    amount: str | None = None  # when approving less than was asked
    decision: str = ""  # why; needed when rejecting


@command("claims.claim.decide", permission=DECIDE, audiences=MANAGE)
def claim_decide(ctx: Context, data: Decide) -> dict[str, Any]:
    """Approve a claim against the place (all that was asked, or less) or reject it, saying why."""
    found = shapes.claim(filing.decide(ctx, data.id, data.approve, amount=data.amount, decision=data.decision))
    return shapes.named(found, *PLACES)


@query("claims.claim.filed", permission=FILE, audiences=MANAGE)
def claim_filed(ctx: Context, data: Page) -> dict[str, Any]:
    """Claims filed for this place against others, newest first."""
    found = page_of(ctx, lambda after, limit: store().claims.by_place(ctx.container.id, after, limit), data,
                    shapes.claim)
    return shapes.named(found, *PLACES)


OPERATIONS = [claim_list, claim_show, claim_decide, claim_filed]
