"""What documents keeps. A document is something a place issues and numbers: a proof of delivery, a delivery note,
or a kind a package adds. It is about something (``subject_type`` and ``subject_id``, such as a shipment), says
what it says in ``data``, and may hold files. Its number runs per place, prefix and year: ``POD-2026-000017``.
A document is never changed; it can only be voided, saying why."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

DOCUMENT = "documents.document"
PROOF_OF_DELIVERY, DELIVERY_NOTE = "documents.proof_of_delivery", "documents.delivery_note"
PREFIXES = {PROOF_OF_DELIVERY: "POD", DELIVERY_NOTE: "DN"}  # other kinds use "DOC" unless given one


@dataclass
class Document:
    id: UUID
    container_id: UUID
    kind: str
    number: str
    subject_type: str = ""
    subject_id: str = ""
    title: str = ""
    data: dict[str, Any] = field(default_factory=dict)
    files: list[str] = field(default_factory=list)
    issued_by: UUID | None = None
    issued_at: datetime | None = None
    voided_at: datetime | None = None
    void_reason: str = ""
