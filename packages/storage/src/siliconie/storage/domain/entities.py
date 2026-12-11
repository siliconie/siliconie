"""A stored file's record. The bytes live with a provider, under ``key``; the record says which."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

PENDING, READY, DELETED = "pending", "ready", "deleted"
STATUSES = (PENDING, READY, DELETED)


@dataclass
class File:
    id: UUID
    container_id: UUID
    name: str
    content_type: str
    size: int  # in bytes: declared when the upload starts, and checked when it ends
    provider: str  # the plug-in name of the provider holding the bytes
    key: str  # where that provider holds them
    status: str = PENDING
    purpose: str = ""  # what a package keeps it for, such as "form.answer"; empty for a person's own upload
    sha256: str = ""
    created_by: UUID | None = None
    created_at: datetime | None = None
    stored_at: datetime | None = None
    deleted_at: datetime | None = None

    @property
    def ready(self) -> bool:
        return self.status == READY
