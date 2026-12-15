"""How documents are shown."""
from __future__ import annotations

from typing import Any

from ..domain import entities as e


def document(d: e.Document) -> dict[str, Any]:
    return {"id": d.id, "kind": d.kind, "number": d.number, "subject_type": d.subject_type,
            "subject_id": d.subject_id, "title": d.title, "data": d.data, "files": d.files,
            "issued_by": d.issued_by, "issued_at": d.issued_at, "void": d.voided_at is not None,
            "voided_at": d.voided_at, "void_reason": d.void_reason}
