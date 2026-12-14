"""What geo keeps: the addresses a person saved, to pick again at a checkout or when sending something."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

MAX_SAVED = 50


@dataclass
class SavedAddress:
    id: UUID
    owner_id: UUID  # the actor who saved it
    label: str
    address: dict[str, Any] = field(default_factory=dict)
    default: bool = False
    created_at: datetime | None = None
    updated_at: datetime | None = None
