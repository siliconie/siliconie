"""Assays (``manage``): recording what samples were found to hold, withdrawing wrong ones, checking others', and the
latest results for something."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import testing
from ..application.ports import refusals, store, subjects
from ..domain import entities as e

MANAGE = ["manage"]
READ, WRITE, CHECK = "assays.read", "assays.record", "assays.check"
PERMISSIONS = [READ, WRITE, CHECK]


def shape(x: e.Assay) -> dict[str, Any]:
    return {"id": x.id, "subject_type": x.subject_type, "subject": x.subject_id, "subject_label": x.subject_label,
            "source": x.source, "results": x.results, "lab_name": x.lab_name, "sample_ref": x.sample_ref,
            "sampled_on": x.sampled_on, "reported_on": x.reported_on, "report_file": x.report_file,
            "notes": x.notes, "status": x.status, "recorded_by": x.recorded_by, "checked": x.checked_by is not None,
            "checked_by": x.checked_by, "checked_at": x.checked_at, "check_note": x.check_note,
            "withdrawn_reason": x.withdrawn_reason, "created_at": x.created_at}


@dataclass
class Nothing:
    pass


@query("assays.subjects", permission=READ, audiences=MANAGE)
def kinds(ctx: Context, data: Nothing) -> dict[str, Any]:
    """What assays can be about here."""
    return {"items": [{"key": s.key, "label": str(s.label)} for s in subjects()]}


@dataclass
class Record:
    results: list[dict[str, Any]]  # [{"name": "Au", "value": "12.4", "unit": "g/t"}]
    subject_type: str = ""  # such as lots.lot; empty for something not kept here
    subject: UUID | None = None
    subject_label: str = ""  # when it's about something not kept here
    source: str = "declared"  # declared, or lab with the lab's report attached
    lab_name: str = ""
    sample_ref: str = ""
    sampled_on: str | None = None
    reported_on: str | None = None
    report_file: str = ""  # a storage file id
    notes: str = ""


@command("assays.assay.record", permission=WRITE, audiences=MANAGE)
def record(ctx: Context, data: Record) -> dict[str, Any]:
    with refusals():
        return shape(testing.record(ctx, vars(data)))


@dataclass
class Filter:
    subject_type: str = ""
    subject: UUID | None = None


@query("assays.assay.list", permission=READ, audiences=MANAGE)
def assay_list(ctx: Context, data: Filter) -> dict[str, Any]:
    found = store().assays.of(ctx.container.id, subject_type=data.subject_type, subject=data.subject)
    return {"items": [shape(x) for x in found]}


@dataclass
class One:
    id: UUID


@query("assays.assay.show", permission=READ, audiences=MANAGE)
def show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shape(testing.assay(ctx, data.id))


@dataclass
class Reason:
    id: UUID
    reason: str


@command("assays.assay.withdraw", permission=WRITE, audiences=MANAGE)
def withdraw(ctx: Context, data: Reason) -> dict[str, Any]:
    """A wrong assay is withdrawn with a reason, never edited; record it again."""
    with refusals():
        return shape(testing.withdraw(ctx, data.id, data.reason))


@dataclass
class Check:
    id: UUID
    note: str = ""  # against the report, or our own sample S-114


@command("assays.assay.check", permission=CHECK, audiences=MANAGE)
def check(ctx: Context, data: Check) -> dict[str, Any]:
    """Say an assay holds. Nobody checks their own."""
    with refusals():
        return shape(testing.check(ctx, data.id, data.note))


@dataclass
class Latest:
    subject_type: str
    subject: UUID


@query("assays.latest", permission=READ, audiences=MANAGE)
def latest(ctx: Context, data: Latest) -> dict[str, Any]:
    """Each result's newest value for something, from assays still standing."""
    return {"items": testing.latest(ctx.container.id, data.subject_type, data.subject)}


OPERATIONS = [kinds, record, assay_list, show, withdraw, check, latest]
