"""Deciding claims, for platform staff (``platform``)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Invalid, Page, command, page_of, query

from ..application import claims
from ..application.ports import refusals, store
from ..domain import entities as e
from . import shapes

PLATFORM = ["platform"]
REVIEW = "verification.review"
PERMISSIONS = [REVIEW]


@dataclass
class Queue(Page):
    status: str = "open"  # open (submitted or under review), or one status
    kind: str = ""
    place: UUID | None = None
    people: bool | None = None  # only people's own claims (true), only places' (false)
    text: str = ""  # part of the place's name


@query("verification.review.list", permission=REVIEW, audiences=PLATFORM)
def review_list(ctx: Context, data: Queue) -> dict[str, Any]:
    """Claims to decide, and those decided. The oldest waiting come last on the first page: newest first. Search by
    the place's name with ``text``."""
    if data.status not in ("open", "", *e.STATUSES):
        raise Invalid(fields={"status": "invalid_verification_status"})
    statuses = list(e.OPEN) if data.status == "open" else [data.status] if data.status else []
    places = None
    if data.text.strip():
        from siliconie.container.interface import api as containers

        places = containers.places_named(data.text.strip(), limit=500)
    return page_of(ctx, lambda after, limit: store().claims.page(
        after, limit, place=data.place, own=data.people, statuses=statuses, kind=data.kind, places=places), data,
        lambda c: shapes.claim(c, staff=True))


@dataclass
class One:
    id: UUID


@query("verification.review.show", permission=REVIEW, audiences=PLATFORM)
def review_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.claim(claims.get_any(data.id), full=True, staff=True)


@command("verification.review.start", permission=REVIEW, audiences=PLATFORM)
def review_start(ctx: Context, data: One) -> dict[str, Any]:
    """Take a claim, so others see someone is on it."""
    with refusals():
        return shapes.claim(claims.start(ctx, data.id), full=True, staff=True)


@dataclass
class Verify:
    id: UUID
    checks: list[dict[str, Any]]  # [{"check": "Number matches the BRELA record", "result": "passed", "note": ""}]
    method: str  # document_review, registry_lookup, site_visit, third_party, video_call, other
    valid_until: datetime | None = None  # none: no end
    note: str = ""


@command("verification.review.verify", permission=REVIEW, audiences=PLATFORM)
def review_verify(ctx: Context, data: Verify) -> dict[str, Any]:
    with refusals():
        return shapes.claim(claims.verify(ctx, data.id, vars(data)), full=True, staff=True)


@dataclass
class Reject:
    id: UUID
    note: str  # why, shown to whoever made it
    checks: list[dict[str, Any]] = field(default_factory=list)
    method: str = ""


@command("verification.review.reject", permission=REVIEW, audiences=PLATFORM)
def review_reject(ctx: Context, data: Reject) -> dict[str, Any]:
    with refusals():
        return shapes.claim(claims.reject(ctx, data.id, vars(data)), full=True, staff=True)


@dataclass
class Revoke:
    id: UUID
    reason: str


@command("verification.review.revoke", permission=REVIEW, audiences=PLATFORM)
def review_revoke(ctx: Context, data: Revoke) -> dict[str, Any]:
    """Take back a verification, for example when evidence turns out false."""
    with refusals():
        return shapes.claim(claims.revoke(ctx, data.id, data.reason), full=True, staff=True)


OPERATIONS = [review_list, review_show, review_start, review_verify, review_reject, review_revoke]
