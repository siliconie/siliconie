"""Authority's events. They carry ids and role codes only."""
from uuid import UUID

from siliconie.kernel import event


@event("authority.assignment.granted")
class Granted:
    assignment: UUID
    person: UUID
    container: UUID
    role: str
    origin: str


@event("authority.assignment.revoked")
class Revoked:
    assignment: UUID
    person: UUID
    container: UUID
    role: str


@event("authority.assignment.suspended")
class Suspended:
    assignment: UUID
    person: UUID
    container: UUID
    role: str


@event("authority.assignment.restored")
class Restored:
    assignment: UUID
    person: UUID
    container: UUID
    role: str


@event("authority.assignment.expired")
class Expired:
    assignment: UUID
    person: UUID
    container: UUID
    role: str


@event("authority.role.changed")
class RoleChanged:
    role: UUID
    code: str
    container: UUID | None
    change: str  # created, updated, deleted, synced


@event("authority.ownership.transferred")
class OwnershipTransferred:
    resource: str
    resource_id: str
    container: UUID
    owner: UUID | None
    previous_owner: UUID | None




@event("authority.crossing.opened")
class CrossingOpened:
    crossing: UUID
    person: UUID
    container: UUID
    reason: str
    until: str  # ISO time


@event("authority.crossing.closed")
class CrossingClosed:
    crossing: UUID
    person: UUID
    container: UUID


ALL = [Granted, Revoked, Suspended, Restored, Expired, RoleChanged, OwnershipTransferred, CrossingOpened,
       CrossingClosed]
