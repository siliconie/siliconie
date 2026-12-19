"""What credentials tells other packages. Numbers and files are never in an event."""
from __future__ import annotations

from datetime import date
from uuid import UUID

from siliconie.kernel import event


@event("credentials.record.expiring")
class RecordExpiring:
    """One of its reminders is due, and nothing replaces it yet."""

    record: UUID
    container: UUID
    person: UUID | None
    kind: UUID | None
    expires_on: date


@event("credentials.record.expired")
class RecordExpired:
    """Its last day has passed, and nothing replaced it."""

    record: UUID
    container: UUID
    person: UUID | None
    kind: UUID | None
    expires_on: date


@event("credentials.record.checked")
class RecordChecked:
    record: UUID
    container: UUID  # the place that checked
    passed: bool


EVENTS = [RecordExpiring, RecordExpired, RecordChecked]
