"""What passes tells other packages: the package that issued a pass hears when its holder is let in."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("passes.admitted")
class Admitted:
    pass_id: UUID
    container: UUID
    subject_kind: str
    subject_id: UUID | None
    person: UUID | None
    gate: str


@event("passes.undone")
class Undone:
    """A door took back an admission (a mistaken scan)."""

    pass_id: UUID
    container: UUID
    subject_kind: str
    subject_id: UUID | None
    person: UUID | None


@event("passes.issued")
class Issued:
    pass_id: UUID
    container: UUID
    person: UUID | None


EVENTS = [Admitted, Undone, Issued]
