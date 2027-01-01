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


@dataclass
class UploadFor:
    place: UUID
    name: str
    content_type: str
    size: int


@command("verification.review.upload", permission=REVIEW, audiences=PLATFORM)
def review_upload(ctx: Context, data: UploadFor) -> dict[str, Any]:
    """Start uploading a file a place sent outside the system (by email, WhatsApp, in person), to keep with a
    verification by hand: put its bytes at the answer's address, then name it in ``verification.review.record``."""
    with refusals():
        made, upload = claims.upload_for(ctx, data.place, data.name, data.content_type, data.size)
    return {"file": made, "upload": upload}


@dataclass
class Record:
    place: UUID
    kind: str  # business_registration, tax_registration, licence, identity, ...
    title: str
    received: str  # how the documents came: email, whatsapp, in_person, post, other
    note: str  # what was checked, at least a few words
    details: dict[str, Any] = field(default_factory=dict)  # such as {"number": "...", "issuer": "BRELA"}
    evidence: list[dict[str, Any]] = field(default_factory=list)  # [{"file": <uploaded file id>, "label": ""}]
    checks: list[dict[str, Any]] = field(default_factory=list)  # none: one saying the documents were checked
    method: str = ""  # none: document_review
    valid_until: datetime | None = None  # none: no end


@command("verification.review.record", permission=REVIEW, audiences=PLATFORM)
def review_record(ctx: Context, data: Record) -> dict[str, Any]:
    """Verify a place by hand, when it sent its documents outside the system: a verified claim decided by the
    caller, with how the documents came, a note and any files. Refused while the place has a claim of that kind
    waiting: decide that one instead."""
    with refusals():
        return shapes.claim(claims.record(ctx, data.place, vars(data)), full=True, staff=True)


OPERATIONS = [review_list, review_show, review_start, review_verify, review_reject, review_revoke, review_upload,
              review_record]
