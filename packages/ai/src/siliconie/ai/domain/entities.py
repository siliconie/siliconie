"""What AI help is: a person in a place asks for a task (write, summarise, translate, rewrite, classify), a provider
answers, and the answer is kept as a draft labelled as made with AI. A draft changes nothing by itself: a person
applies it, and what they apply is theirs."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

LABEL = "Made with AI"

WRITE, SUMMARISE, TRANSLATE, REWRITE, CLASSIFY = "write", "summarise", "translate", "rewrite", "classify"
READ = "read"  # read what's written in images (a scan, a photo) and answer as asked
TASKS = (WRITE, SUMMARISE, TRANSLATE, REWRITE, CLASSIFY, READ)
IMAGE_TYPES = ("image/jpeg", "image/png", "image/webp", "image/gif")
MOST_IMAGES = 5
MOST_IMAGE_BYTES = 5 * 1024 * 1024  # each, as the providers take them

READY, FAILED, APPLIED, DISCARDED = "ready", "failed", "applied", "discarded"
STATUSES = (READY, FAILED, APPLIED, DISCARDED)

MOST_TEXT = 60_000  # characters a task may read
MOST_INSTRUCTION = 2_000
MOST_LABELS = 30


@dataclass
class Consent:
    """A person agreed that AI may read what they give it in a place. Taking it back stops further requests."""

    id: UUID
    person_id: UUID
    container_id: UUID
    granted_at: datetime
    revoked_at: datetime | None = None

    @property
    def active(self) -> bool:
        return self.revoked_at is None


@dataclass
class Draft:
    id: UUID
    container_id: UUID
    person_id: UUID | None
    task: str
    instruction: str = ""
    subject_kind: str = ""  # what it is about, when a package asked: such as "cases.case"
    subject_id: str = ""
    input_chars: int = 0
    output: str = ""
    status: str = READY
    provider: str = ""
    model: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    error: str = ""
    created_at: datetime | None = None
    applied_at: datetime | None = None
    applied_by: UUID | None = None
