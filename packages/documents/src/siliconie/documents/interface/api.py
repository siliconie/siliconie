"""What other packages may use of documents. Kinds are types under ``documents.document``
(``documents.proof_of_delivery``, ``documents.delivery_note``, and any a package declares). ``ctx`` is in the
place that issues.

    from siliconie.documents.interface import api as documents

    file, upload = documents.upload(ctx, "door.jpg", "image/jpeg", 81234)   # the client sends the bytes
    pod = documents.issue(ctx, documents.PROOF_OF_DELIVERY, subject_type="logistics.shipment", subject_id=s.id,
                          data={"received_by": "Neema"}, files=[file["id"]])
    pod["number"]   # "POD-2026-000017"
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from ..application import issuing
from ..domain.entities import DELIVERY_NOTE, DOCUMENT, PROOF_OF_DELIVERY  # noqa: F401
from . import shapes

FILE = issuing.FILE


def kinds() -> list[str]:
    return issuing.kinds()


def upload(ctx: Context, name: str, content_type: str, size: int, person: UUID | None = None
           ) -> tuple[dict[str, Any], dict[str, Any]]:
    """Start uploading a file (a picture, a PDF; 15 MB unless the place says otherwise) for a document."""
    return issuing.upload(ctx, name, content_type, size, person)


def issue(ctx: Context, kind: str, *, subject_type: str = "", subject_id: Any = "", title: str = "",
          data: dict[str, Any] | None = None, files: list[Any] | None = None, prefix: str = "") -> dict[str, Any]:
    """Number and keep a document. Files must be the place's uploads for documents; ones whose bytes have arrived
    are made ready here. Raises Invalid naming a wrong field, NotFound for an unknown kind."""
    return shapes.document(issuing.issue(ctx, kind, subject_type=subject_type, subject_id=subject_id, title=title,
                                         data=data, files=files, prefix=prefix))


def about(ctx: Context | None, subject_type: str, subject_id: Any) -> list[dict[str, Any]]:
    """Documents about something, of the place in ``ctx`` (or of every place, with None), oldest first."""
    return [shapes.document(d) for d in issuing.about(ctx, subject_type, subject_id)]


def show(ctx: Context, document_id: Any) -> dict[str, Any]:
    """A document of the place with links to its files. Raises NotFound."""
    d = issuing.get(ctx, document_id)
    return {**shapes.document(d), "links": issuing.links(ctx, d)}
