"""What sharing keeps.

A **share** lets whoever holds its link see one thing, such as a document, until it ends or is taken back. The link
carries a **token**. The token is shown once, to the person who made the share, and only its hash is kept: nobody can
read a working link out of the database. What a holder sees is up to the package that owns the thing."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

LIVE, ENDED, REVOKED = "live", "ended", "revoked"
STATUSES = (LIVE, ENDED, REVOKED)

MAX_NOTE = 200
MAX_ID = 64  # a thing's id, as its package writes it
MAX_TYPE = 100
MAX_LIVE = 50  # working links to one thing
MAX_PARTS = 50  # parts read at once
USUAL_DAYS = 30  # how long a share lasts unless its maker says
MOST_DAYS = 365


@dataclass
class Share:
    id: UUID
    container_id: UUID  # the thing's place
    subject_type: str
    subject_id: str
    token_hash: str
    ends_at: datetime
    within: str = ""  # what the thing is part of, such as a section's document
    options: dict[str, Any] = field(default_factory=dict)  # as the thing's package understands them
    note: str = ""  # who it is for; only those who may share the thing see it
    sign_in: bool = False  # only people who are signed in may open it
    created_by: UUID | None = None
    created_at: datetime | None = None
    revoked_by: UUID | None = None
    revoked_at: datetime | None = None
    opens: int = 0
    opened_at: datetime | None = None  # last

    def status(self, now: datetime) -> str:
        if self.revoked_at is not None:
            return REVOKED
        return LIVE if now < self.ends_at else ENDED
