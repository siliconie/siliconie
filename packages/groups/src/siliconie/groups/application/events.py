"""What groups tell other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("groups.member.joined")
class Joined:
    group: UUID
    container: UUID
    person: UUID
    group_name: str
    role: str


@event("groups.member.requested")
class Requested:
    group: UUID
    container: UUID
    person: UUID
    group_name: str
    leaders: list[UUID]


@event("groups.member.declined")
class Declined:
    group: UUID
    container: UUID
    person: UUID
    group_name: str


@event("groups.meeting.recorded")
class Recorded:
    meeting: UUID
    group: UUID
    container: UUID
    held_on: str
    present: int


EVENTS = [Joined, Requested, Declined, Recorded]
