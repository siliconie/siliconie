"""What a pass is: a code that lets one person (or a named guest) into something, a set number of times, within a
window; and each time it was shown at a door."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

ACTIVE, USED, REVOKED = "active", "used", "revoked"
STATUSES = (ACTIVE, USED, REVOKED)
# What a scan found.
ADMITTED, ALREADY_USED, CANCELLED, TOO_EARLY, EXPIRED, UNKNOWN, WRONG_GATE = (
    "admitted", "already_used", "revoked", "too_early", "expired", "unknown", "wrong_gate")
OUTCOMES = (ADMITTED, ALREADY_USED, CANCELLED, TOO_EARLY, EXPIRED, UNKNOWN, WRONG_GATE)
MOST_USES = 1000
ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"  # nothing that reads like another (0/O, 1/I/L)
CODE_LENGTH = 12


@dataclass
class Pass:
    id: UUID
    container_id: UUID
    code: str
    subject_kind: str = ""  # what it lets into, as the package that issued it names it ("events.ticket")
    subject_id: UUID | None = None
    label: str = ""  # shown on the pass and at the door ("VIP, Day 1")
    person_id: UUID | None = None  # the holder, when they have an account
    holder_name: str = ""  # the holder's name otherwise, or as printed
    gates: list[str] | None = None  # the doors it opens; none means any
    valid_from: datetime | None = None
    valid_until: datetime | None = None
    uses_allowed: int = 1
    uses: int = 0
    status: str = ACTIVE
    reason: str = ""  # why it was revoked
    issued_by: UUID | None = None
    issued_at: datetime | None = None
    last_used_at: datetime | None = None


@dataclass
class Scan:
    id: UUID
    container_id: UUID
    pass_id: UUID | None
    at: datetime
    by: UUID | None
    gate: str
    outcome: str
    undone: bool = False
