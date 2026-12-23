"""What verification tells other packages."""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from siliconie.kernel import event


@event("verification.claim.submitted")
class Submitted:
    claim: UUID
    container: UUID
    person: UUID | None
    kind: str


@event("verification.claim.decided")
class Decided:
    """A claim was verified, rejected or revoked."""

    claim: UUID
    container: UUID
    person: UUID | None
    kind: str
    status: str
    by: UUID | None


@event("verification.claim.expiring")
class Expiring:
    claim: UUID
    container: UUID
    person: UUID | None
    kind: str
    valid_until: datetime


@event("verification.claim.expired")
class Expired:
    claim: UUID
    container: UUID
    person: UUID | None
    kind: str
    valid_until: datetime


EVENTS = [Submitted, Decided, Expiring, Expired]
