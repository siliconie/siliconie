"""What contacts keeps.

A **contact** is someone a place deals with: a person (a customer, a supplier's clerk, a candidate, a parent) or an
organisation (a company, a school, a ministry). It belongs to one place, and only that place's staff see it. It need
not use the platform; when it does, it may be linked to the person's account. A person may work for an organisation
kept here too. Contacts are archived, never deleted, so what other packages kept about them still reads; two that
turn out to be the same are merged into one, and the other points at it from then on."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

CONTACT = "contact"  # the type other packages name a contact by
PERSON, ORGANISATION = "person", "organisation"
KINDS = (PERSON, ORGANISATION)


@dataclass
class Contact:
    id: UUID
    container_id: UUID
    kind: str
    name: str
    title: str = ""  # a person's job, such as "Buyer"
    organisation_id: UUID | None = None  # the organisation a person works for, kept here too
    emails: list[str] = field(default_factory=list)
    phones: list[str] = field(default_factory=list)
    address: str = ""
    website: str = ""
    tags: list[str] = field(default_factory=list)
    owner_id: UUID | None = None  # the member who looks after them
    person_id: UUID | None = None  # their account on the platform, if they have one
    note: str = ""
    archived: bool = False
    merged_into_id: UUID | None = None  # merged into another contact, which is the one to use
    created_by: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
