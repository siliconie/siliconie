"""Filing claims, for people (``member``) and for places' staff (``manage``): who may claim for what is the
subject's package's to say. Evidence is uploaded first."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import filing
from ..application.ports import store
from . import shapes
from .manage import FILE

BOTH = ["member", "manage"]
MEMBER = ["member"]
PLACES = ("against", "for_place")  # the places named beside their ids in each answer


@dataclass
class Upload:
    subject_type: str
    subject_id: str
    name: str
    content_type: str
    size: int


@command("claims.evidence.upload", permission=FILE, audiences=BOTH)
def evidence_upload(ctx: Context, data: Upload) -> dict[str, Any]:
    """Start uploading evidence for a claim: a picture, a video or a PDF. Give its file id when you file."""
    found, upload = filing.upload(ctx, data.subject_type, data.subject_id, data.name, data.content_type, data.size)
    return {"file": found, "upload": upload}


@dataclass
class File:
    subject_type: str  # such as logistics.shipment
    subject_id: str
    kind: str  # lost, damaged, late or other
    amount: str
    description: str
    currency: str = "TZS"
    files: list[str] = field(default_factory=list)


@command("claims.claim.file", permission=FILE, audiences=BOTH)
def claim_file(ctx: Context, data: File) -> dict[str, Any]:
    """Claim for something that went wrong: what, how much, and the evidence. One open claim per thing."""
    given = {k: v for k, v in vars(data).items() if k not in ("subject_type", "subject_id")}
    found = shapes.claim(filing.file(ctx, data.subject_type, data.subject_id, given))
    return shapes.named(found, *PLACES)


@query("claims.claim.mine", permission=FILE, audiences=MEMBER)
def claim_mine(ctx: Context, data: Page) -> dict[str, Any]:
    """Claims you filed, newest first, and what became of them."""
    found = page_of(ctx, lambda after, limit: store().claims.by_person(ctx.actor.id, after, limit), data,
                    shapes.claim)
    return shapes.named(found, *PLACES)


OPERATIONS = [evidence_upload, claim_file, claim_mine]
