"""What versions keeps.

A **repository** holds a tree of **items**. What an item says is its **content**, which never changes: an edit makes new
content. A **revision** is the whole tree at one moment: which items, with which content, under which parent, in which
order. A **branch** points at its latest revision. An **edition** is a name for one revision."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, NamedTuple
from uuid import UUID

# Types
REPOSITORY, DOCUMENT = "versions.repository", "versions.document"
ITEM = "versions.item"  # an item of any repository, as other packages point at one

# Repositories
ACTIVE, ARCHIVED = "active", "archived"

# Branches
OPEN, CLOSED = "open", "closed"
MAIN = "main"

# How a revision came about
SAVE, RESTORE, MERGE, COPY = "save", "restore", "merge", "copy"

# What happened to an item
ADDED, EDITED, MOVED, REMOVED = "added", "edited", "moved", "removed"

MAX_ITEMS, MAX_DEPTH, MAX_CHANGES, MAX_BRANCHES = 5000, 12, 500, 200
MAX_TITLE, MAX_BODY, MAX_NAME, MAX_MESSAGE = 300, 200_000, 80, 2000


class Entry(NamedTuple):
    """Where an item is in a tree, and what it says there. ``rank`` orders it among its siblings."""

    content: UUID
    parent: UUID | None
    rank: int


Entries = dict[UUID, Entry]


@dataclass
class Repository:
    id: UUID
    container_id: UUID
    kind: str  # a type that extends versions.repository
    title: str
    description: str = ""
    status: str = ACTIVE
    subject_type: str = ""  # what it belongs to, such as a course; another package's type and id
    subject_id: str = ""
    main_id: UUID | None = None  # its main branch
    revisions: int = 0  # the last number given
    created_by: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass
class Branch:
    id: UUID
    repository_id: UUID
    name: str
    head_id: UUID | None = None  # its latest revision; None while nothing was saved
    base_id: UUID | None = None  # the revision it started from
    status: str = OPEN
    protected: bool = False  # only managers save to it
    created_by: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass
class Item:
    id: UUID
    repository_id: UUID
    type: str


@dataclass
class Content:
    id: UUID
    repository_id: UUID
    item_id: UUID
    title: str
    body: str = ""
    fields: dict[str, Any] = field(default_factory=dict)
    files: list[str] = field(default_factory=list)  # the ids of files in its fields
    hash: str = ""  # empty once erased, so it is never taken for new content
    erased_at: datetime | None = None
    created_at: datetime | None = None


@dataclass
class Revision:
    id: UUID
    repository_id: UUID
    branch_id: UUID
    number: int
    how: str = SAVE
    parent_id: UUID | None = None
    merged_id: UUID | None = None  # the revision of another branch it brought in
    message: str = ""
    hash: str = ""  # of the tree; equal trees have equal hashes
    items: int = 0
    # item id -> {"how": [...], "content": its content now, or what it was when removed}
    changed: dict[str, Any] = field(default_factory=dict)
    created_by: UUID | None = None
    created_at: datetime | None = None


@dataclass
class Edition:
    id: UUID
    repository_id: UUID
    revision_id: UUID
    name: str
    note: str = ""
    created_by: UUID | None = None
    created_at: datetime | None = None
