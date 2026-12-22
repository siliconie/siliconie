"""What contacts tells other packages. Addresses are never in an event."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("contacts.contact.created")
class ContactCreated:
    contact: UUID
    container: UUID
    kind: str


@event("contacts.contact.updated")
class ContactUpdated:
    contact: UUID
    container: UUID


@event("contacts.contact.archived")
class ContactArchived:
    contact: UUID
    container: UUID
    archived: bool  # False: in use again


@event("contacts.contact.merged")
class ContactMerged:
    """``merged`` turned out to be ``into``: what points at ``merged`` should point at ``into`` from now on."""

    merged: UUID
    into: UUID
    container: UUID


EVENTS = [ContactCreated, ContactUpdated, ContactArchived, ContactMerged]
