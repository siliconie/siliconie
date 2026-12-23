"""What a ballot is: a question put to a group, its options, who may vote, and what they chose."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

POLL, VOTE, ELECTION = "poll", "vote", "election"  # advisory; a decision; choosing people for seats
KINDS = (POLL, VOTE, ELECTION)
ONE, MANY = "one", "many"  # pick one option, or up to ``most``
DRAFT, SCHEDULED, OPEN, CLOSED, CANCELLED = "draft", "scheduled", "open", "closed", "cancelled"
STATUSES = (DRAFT, SCHEDULED, OPEN, CLOSED, CANCELLED)
MEMBERS, LISTED = "members", "listed"  # everyone in the place when it opens, or the people named
MOST_OPTIONS, MOST_LISTED = 50, 10000


@dataclass
class Ballot:
    id: UUID
    container_id: UUID
    title: str
    description: str = ""
    kind: str = POLL
    choice: str = ONE
    most: int = 1  # how many options a voter may pick, with ``many``
    seats: int = 1  # how many options win
    secret: bool = True  # nobody, staff included, can see who chose what
    live: bool = False  # voters see the count while it is open; otherwise only once closed
    voters: str = MEMBERS
    quorum: int = 0  # the share of those who may vote that must vote, in percent, for a result to stand
    opens_at: datetime | None = None
    closes_at: datetime | None = None
    status: str = DRAFT
    eligible: int = 0  # how many may vote, counted when it opened
    result: dict[str, Any] = field(default_factory=dict)
    reason: str = ""  # why it was cancelled
    created_by: UUID | None = None
    created_at: datetime | None = None
    opened_at: datetime | None = None
    closed_at: datetime | None = None


@dataclass
class Option:
    id: UUID
    ballot_id: UUID
    label: str
    position: int = 0
    person_id: UUID | None = None  # a candidate, in an election


@dataclass
class Elector:
    """Someone who may vote, and whether and when they did. Never what they chose."""

    id: UUID
    ballot_id: UUID
    person_id: UUID
    listed: bool = False  # named before it opened, rather than counted from the members
    voted_at: datetime | None = None


@dataclass
class Choice:
    """One option chosen on one ballot paper. In a secret ballot it names nobody."""

    id: UUID
    ballot_id: UUID
    option_id: UUID
    person_id: UUID | None = None
