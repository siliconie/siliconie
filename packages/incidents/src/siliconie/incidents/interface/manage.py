"""Incidents (``manage``): reports from the place, investigation, actions, the authorities, and the figures."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import handling
from ..application.ports import refusals, store
from . import shapes

MANAGE = ["manage"]
READ, HANDLE = "incidents.read", "incidents.handle"
PERMISSIONS = [READ, HANDLE]
PARTS = ("kind", "severity", "people", "location", "description", "immediate_action", "photos")


@dataclass
class Report:
    kind: str  # injury, near_miss, property_damage, environmental, dangerous_occurrence, security, ill_health, other
    location: str
    description: str
    severity: str = "minor"  # minor, moderate, serious, major, fatal
    happened_at: datetime | None = None  # none: now
    immediate_action: str | None = None
    about: dict | None = None  # {"kind": "sitelogs.site", "id": "..."}
    people: list[dict] | None = None  # [{"name", "person", "role", "injury", "treatment", "days_lost"}]
    photos: list[str] | None = None


def given(data: Any) -> dict[str, Any]:
    return {k: getattr(data, k) for k in (*PARTS, "happened_at", "about") if getattr(data, k, None) is not None}


@command("incidents.incident.report", permission=HANDLE, audiences=MANAGE)
def incident_report(ctx: Context, data: Report) -> dict[str, Any]:
    with refusals():
        return shapes.incident(handling.report(ctx, given(data)))


@dataclass
class Change:
    id: UUID
    kind: str | None = None
    severity: str | None = None
    location: str | None = None
    description: str | None = None
    immediate_action: str | None = None
    people: list[dict] | None = None
    photos: list[str] | None = None


@command("incidents.incident.change", permission=HANDLE, audiences=MANAGE)
def incident_change(ctx: Context, data: Change) -> dict[str, Any]:
    with refusals():
        return shapes.incident(handling.change(ctx, data.id, given(data)))


@dataclass
class Investigate:
    id: UUID
    lead: UUID | None = None
    findings: str | None = None
    root_cause: str | None = None  # people, equipment, process, environment, materials, management, other
    causes: str | None = None


@command("incidents.incident.investigate", permission=HANDLE, audiences=MANAGE)
def incident_investigate(ctx: Context, data: Investigate) -> dict[str, Any]:
    with refusals():
        parts = {k: getattr(data, k) for k in ("findings", "root_cause", "causes") if getattr(data, k) is not None}
        return shapes.incident(handling.investigate(ctx, data.id, data.lead, parts))


@dataclass
class Action:
    id: UUID
    title: str
    owner: UUID
    due_on: date | None = None


@command("incidents.action.add", permission=HANDLE, audiences=MANAGE)
def action_add(ctx: Context, data: Action) -> dict[str, Any]:
    with refusals():
        return shapes.incident(handling.add_action(ctx, data.id, data.title, data.owner, data.due_on))


@dataclass
class Finish:
    id: UUID
    action: UUID
    note: str


@command("incidents.action.done", permission=HANDLE, audiences=MANAGE)
def action_done(ctx: Context, data: Finish) -> dict[str, Any]:
    with refusals():
        return shapes.incident(handling.finish_action(ctx, data.id, data.action, data.note))


@dataclass
class Authority:
    id: UUID
    authority: str  # e.g. OSHA
    reference: str | None = None
    reported_on: date | None = None  # none: today


@command("incidents.incident.reported", permission=HANDLE, audiences=MANAGE)
def incident_reported(ctx: Context, data: Authority) -> dict[str, Any]:
    """Record when it was reported to the authorities, and their reference."""
    with refusals():
        return shapes.incident(handling.to_authority(ctx, data.id, data.authority, data.reference,
                                                     data.reported_on))


@dataclass
class One:
    id: UUID


@command("incidents.incident.close", permission=HANDLE, audiences=MANAGE)
def incident_close(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.incident(handling.close(ctx, data.id))


@query("incidents.incident.show", permission=READ, audiences=MANAGE)
def incident_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.incident(handling.get(ctx, data.id))


@dataclass
class Filter:
    status: str | None = None
    kind: str | None = None


@query("incidents.incident.list", permission=READ, audiences=MANAGE)
def incident_list(ctx: Context, data: Filter) -> dict[str, Any]:
    rows = store().incidents.of(ctx.container.id, status=data.status, kind=data.kind, start=None, end=None)
    return {"items": [shapes.incident(i) for i in rows[:200]]}


@dataclass
class Period:
    first: date | None = None  # none: the start of last's month
    last: date | None = None  # none: today
    hours: float | None = None  # hours worked in the period, for the lost-time injury frequency rate


@query("incidents.figures", permission=READ, audiences=MANAGE)
def figures(ctx: Context, data: Period) -> dict[str, Any]:
    with refusals():
        return handling.figures(ctx, data.first, data.last, data.hours)


OPERATIONS = [incident_report, incident_change, incident_investigate, action_add, action_done, incident_reported,
              incident_close, incident_show, incident_list, figures]
