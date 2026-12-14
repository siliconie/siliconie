"""Service accounts and their API keys."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

SERVICE = "service"  # the actor type, and the kind of a service account's actor


@dataclass
class Account:
    """A non-person actor that belongs to one place (container), and acts there through API keys."""

    id: UUID
    container_id: UUID
    name: str
    created_at: datetime
    created_by: UUID | None = None
    disabled_at: datetime | None = None

    @property
    def active(self) -> bool:
        return self.disabled_at is None


@dataclass
class Key:
    """An API key of an account. Only a keyed digest of the key is kept; ``prefix`` tells keys apart."""

    id: UUID
    account_id: UUID
    prefix: str
    key_hash: str
    created_at: datetime
    expires_at: datetime
    label: str = ""
    created_by: UUID | None = None
    revoked_at: datetime | None = None
    last_used_at: datetime | None = None
    scopes: list[str] = field(default_factory=lambda: ["*"])

    def usable(self, now: datetime) -> bool:
        return self.revoked_at is None and self.expires_at > now
