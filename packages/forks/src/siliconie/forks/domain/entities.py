"""What forks keeps.

A **fork** is a repository of its own, made as a copy of an **original**. Inside it a protected branch holds the
original as it was last fetched, so taking an update is merging that branch. **Twins** say which item or file there is
which one here, so both can go either way."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

NOBODY, READERS, EVERYONE = "nobody", "readers", "everyone"
ITEM, FILE = "item", "file"

MAX_NOTE, MAX_ATTRIBUTION = 5000, 500
MAX_FILES = 100  # copied at once


@dataclass
class Offer:
    """Who outside its place may copy a repository, and on what terms. Those in its place may anyway."""

    repository_id: UUID
    container_id: UUID
    who: str = NOBODY
    licence: str = "reserved"
    note: str = ""  # the terms, when they are the owner's own
    attribution: str = ""  # how to name the authors
    returns: bool = True  # takes proposals from copies
    updated_by: UUID | None = None
    updated_at: datetime | None = None


@dataclass
class Fork:
    id: UUID  # the copy's repository
    container_id: UUID
    kind: str
    origin_id: UUID  # the original's repository
    origin_place: UUID
    branch_id: UUID  # holds the original, as it was last fetched
    credits: list[dict[str, Any]] = field(default_factory=list)  # the original first, then what that came from
    created_by: UUID | None = None
    created_at: datetime | None = None


@dataclass
class Import:
    """The original's revision ``theirs`` is the copy's revision ``ours``."""

    id: UUID
    fork_id: UUID
    theirs: UUID
    number: int  # of theirs
    ours: UUID
    created_at: datetime | None = None


@dataclass
class Sent:
    """Changes sent back, as a proposal in the original's place."""

    id: UUID
    fork_id: UUID
    proposal_id: UUID
    ours: UUID  # the copy's revision they were last taken from
    theirs: UUID | None = None  # the original's revision that says the same; None when only some changes were sent
    person_id: UUID | None = None
    created_at: datetime | None = None
