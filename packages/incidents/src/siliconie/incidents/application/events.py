"""What incidents tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("incidents.reported")
class Reported:
    incident: UUID
    container: UUID
    kind: str
    severity: str
    reportable: bool


@event("incidents.lead_given")
class LeadGiven:
    incident: UUID
    container: UUID
    lead: UUID


@event("incidents.action_given")
class ActionGiven:
    incident: UUID
    container: UUID
    owner: UUID
    title: str


@event("incidents.closed")
class Closed:
    incident: UUID
    container: UUID
    reporter: UUID | None


EVENTS = [Reported, LeadGiven, ActionGiven, Closed]
