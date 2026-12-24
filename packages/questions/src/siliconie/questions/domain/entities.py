"""Questions: a place's bank of questions of several kinds, each worth some points, with a difficulty and tags;
and pools that say which questions a draw may take. The answer key is never shown to the person answering."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from uuid import UUID

SINGLE, MULTIPLE, TRUE_FALSE, SHORT, NUMBER, ORDER, MATCH, WRITTEN = (
    "single", "multiple", "true_false", "short", "number", "order", "match", "written")
KINDS = (SINGLE, MULTIPLE, TRUE_FALSE, SHORT, NUMBER, ORDER, MATCH, WRITTEN)
ACTIVE, ARCHIVED = "active", "archived"


@dataclass
class Question:
    id: UUID
    container_id: UUID
    kind: str
    prompt: str
    options: list[dict[str, str]] = field(default_factory=list)  # [{id, label}]; for match, also {id, label, side}
    key: dict = field(default_factory=dict)  # the answer key, by kind (see rules.check)
    points: Decimal = Decimal(1)
    difficulty: int = 3  # 1 easy .. 5 hard
    tags: list[str] = field(default_factory=list)
    explanation: str = ""  # shown after answering, where the asker allows
    media: dict = field(default_factory=dict)  # {image, audio, alt}
    status: str = ACTIVE
    created_by: UUID | None = None
    created_at: datetime | None = None
    changed_at: datetime | None = None


@dataclass
class Pool:
    id: UUID
    container_id: UUID
    name: str
    description: str = ""
    questions: list[str] = field(default_factory=list)  # chosen questions' ids; or
    tags: list[str] = field(default_factory=list)  # any active question with one of these tags
    kinds: list[str] = field(default_factory=list)
    lowest: int = 1
    highest: int = 5
    created_at: datetime | None = None
