"""Documents for a place's staff (``manage``): the documents it issued, read with their files, and voided."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import issuing
from ..application.ports import store
from . import shapes

MANAGE = ["manage"]
READ = "documents.read"
VOID = "documents.void"
PERMISSIONS = [READ, VOID]


@dataclass
class Listing(Page):
    kind: str = ""
    subject_type: str = ""
    subject_id: str = ""


@query("documents.document.list", permission=READ, audiences=MANAGE)
def document_list(ctx: Context, data: Listing) -> dict[str, Any]:
    """The place's documents, newest first, of one kind; or every document about one thing (``subject_type`` and
    ``subject_id``)."""
    if data.subject_type:
        found = issuing.about(ctx, data.subject_type, data.subject_id)
        return {"items": [shapes.document(d) for d in found], "next": None}
    return page_of(ctx, lambda after, limit: store().documents.page(ctx.container.id, data.kind, after, limit),
                   data, shapes.document)


@dataclass
class ById:
    id: UUID


@query("documents.document.show", permission=READ, audiences=MANAGE)
def document_show(ctx: Context, data: ById) -> dict[str, Any]:
    """A document, with a short-lived link to each of its files."""
    d = issuing.get(ctx, data.id)
    return {**shapes.document(d), "links": issuing.links(ctx, d)}


@dataclass
class Void:
    id: UUID
    reason: str


@command("documents.document.void", permission=VOID, audiences=MANAGE)
def document_void(ctx: Context, data: Void) -> dict[str, Any]:
    """Void a document issued by mistake, saying why. It keeps its number; nothing else takes it."""
    return shapes.document(issuing.void(ctx, data.id, data.reason))


OPERATIONS = [document_list, document_show, document_void]
