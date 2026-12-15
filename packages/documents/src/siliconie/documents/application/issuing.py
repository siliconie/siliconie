"""Issuing documents, and finding them. Packages issue them (logistics a proof of delivery when a shipment is
delivered); staff list, read and void them. Files are uploaded through storage for ``documents.file`` in the place
first, and become part of the document when it is issued."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, Invalid, NotFound, new_id, types
from siliconie.storage.interface import api as storage

from ..domain import entities as e
from ..domain import rules
from .ports import as_uuid, now, refusals, store

FILE = "documents.file"  # the storage purpose of a document's files
FILE_LIMITS = (15, ["image/*", "application/pdf"])


def kinds() -> list[str]:
    return types.descendants(e.DOCUMENT, concrete=True)


def upload(ctx: Context, name: str, content_type: str, size: int, person: UUID | None = None
           ) -> tuple[dict[str, Any], dict[str, Any]]:
    """Start uploading a file for a document of the place: answers the file and where to send its bytes."""
    return storage.start(ctx, name, content_type, size, purpose=FILE, person=person, default=FILE_LIMITS)


def _ready(ctx: Context, file_id: str) -> None:
    try:
        found = storage.file(ctx, as_uuid(file_id))
    except ValueError:
        found = None
    if found is None or found["purpose"] != FILE:
        raise Invalid(fields={"files": "document_file_unknown"})
    if found["status"] != "ready":
        storage.finish(ctx, found["id"])


def issue(ctx: Context, kind: str, *, subject_type: str = "", subject_id: Any = "", title: str = "",
          data: dict[str, Any] | None = None, files: list[Any] | None = None, prefix: str = "") -> e.Document:
    """Number and keep a document of the place (``ctx.container``)."""
    if kind not in kinds():
        raise NotFound(code="document_kind_unknown")
    with refusals():
        title = rules.text(title, "title", 200)
        data = rules.data(data)
        files = rules.files(files)
        prefix = rules.prefix(prefix or e.PREFIXES.get(kind, "DOC"))
        subject_type = rules.text(subject_type, "subject_type", 80)
        subject_id = rules.text(str(subject_id or ""), "subject_id", 80)
    for f in files:
        _ready(ctx, f)
    at = now()
    n = store().sequences.next(ctx.container.id, prefix, at.year)
    d = e.Document(id=new_id(), container_id=ctx.container.id, kind=kind, number=rules.number(prefix, at.year, n),
                   subject_type=subject_type, subject_id=subject_id, title=title, data=data, files=files,
                   issued_by=ctx.actor.id if ctx.actor else None, issued_at=at)
    store().documents.add(d)
    return d


def get(ctx: Context, document_id: Any) -> e.Document:
    try:
        found = store().documents.get(as_uuid(document_id))
    except ValueError:
        found = None
    if found is None or found.container_id != ctx.container.id:
        raise NotFound(code="document_not_found")
    return found


def void(ctx: Context, document_id: Any, reason: str) -> e.Document:
    d = get(ctx, document_id)
    if d.voided_at is not None:
        raise Conflict(code="document_void")
    with refusals():
        d.void_reason = rules.text(reason, "reason", 300, required=True)
    d.voided_at = now()
    store().documents.save(d)
    return d


def about(ctx: Context | None, subject_type: str, subject_id: Any) -> list[e.Document]:
    """Documents about something: of the place in ``ctx``, or of every place when ``ctx`` is None."""
    return store().documents.about(ctx.container.id if ctx else None, subject_type, str(subject_id))


def links(ctx: Context, d: e.Document) -> list[dict[str, Any]]:
    """The document's files, each with a short-lived link."""
    found = []
    for f in d.files:
        shown = storage.file(ctx, as_uuid(f))
        if shown is not None and shown["status"] == "ready":
            found.append({"id": shown["id"], "name": shown["name"], "content_type": shown["content_type"],
                          **storage.link(ctx, shown["id"])})
    return found
