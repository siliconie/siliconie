"""What links keeps.

A **link** joins two things of any kind that a package vouches for, such as two items of a document: it goes *from*
one *to* the other, and its **kind** says how ("supports", "replaces"). It belongs to the place of the thing it goes
from. A **kind** of link is declared by a package: its words both ways, whether it reads the same both ways, and
which types it may join.

People who may change the thing a link goes from make links that stand. Others who may only see it can suggest one,
which waits for someone who may change it."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

CONFIRMED, SUGGESTED, REJECTED = "confirmed", "suggested", "rejected"
STATUSES = (CONFIRMED, SUGGESTED, REJECTED)

MAX_NOTE = 500
MAX_ID = 64  # a thing's id, as its package writes it
MAX_TYPE = 100
MAX_FROM = 1000  # links that stand and go from one thing
MAX_WAITING = 100  # suggestions that wait at one thing for a decision
MAX_DEPTH = 3  # steps out a map goes
MAX_MAP = 500  # things on one map


@dataclass(frozen=True)
class End:
    """One side of a link: a thing's type and id. ``within`` is what it is part of, such as an item's document, so
    that removing the larger thing can take every link of its parts with it."""

    type: str
    id: str
    within: str = ""

    @property
    def key(self) -> tuple[str, str]:
        return self.type, self.id


@dataclass(frozen=True)
class KindRules:
    """What a kind of link allows. Empty type lists allow any type."""

    name: str
    symmetric: bool = False  # reads the same both ways, such as "related"
    acyclic: bool = False  # may not come back round to where it started, such as "replaces"
    same_type: bool = False  # joins only things of one type
    from_types: tuple[str, ...] = ()
    to_types: tuple[str, ...] = ()


@dataclass
class Link:
    id: UUID
    container_id: UUID  # the place of the thing it goes from
    kind: str
    from_type: str
    from_id: str
    to_type: str
    to_id: str
    from_within: str = ""
    to_within: str = ""
    status: str = CONFIRMED
    note: str = ""
    created_by: UUID | None = None
    created_at: datetime | None = None
    decided_by: UUID | None = None
    decided_at: datetime | None = None

    @property
    def source(self) -> End:
        return End(self.from_type, self.from_id, self.from_within)

    @property
    def target(self) -> End:
        return End(self.to_type, self.to_id, self.to_within)

    def other(self, key: tuple[str, str]) -> End:
        """The end that is not ``key``."""
        return self.target if self.source.key == key else self.source
