"""A place's jobs and positions, for its staff (``manage``)."""
from __future__ import annotations

from dataclasses import dataclass, fields
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, allowed, command, query

from ..application import organisation as org
from ..application.ports import refusals, store
from ..domain import entities as e
from ..domain.errors import Rejected
from . import shapes

MANAGE = ["manage"]
READ, WRITE, SUCCESSION = "positions.read", "positions.manage", "positions.succession"
PERMISSIONS = [READ, WRITE, SUCCESSION]


def _given(data: Any, leave: tuple[str, ...] = ("id",)) -> dict[str, Any]:
    return {f.name: v for f in fields(data) if f.name not in leave and (v := getattr(data, f.name)) is not None}


@dataclass
class One:
    id: UUID


# -- jobs -----------------------------------------------------------------------------------------------------------
@dataclass
class JobFilter:
    archived: bool = False
    family: str = ""


@query("positions.job.list", permission=READ, audiences=MANAGE)
def job_list(ctx: Context, data: JobFilter) -> dict[str, Any]:
    return {"items": [shapes.job(j) for j in store().jobs.of(ctx.container.id, archived=data.archived,
                                                             family=data.family)]}


@query("positions.job.show", permission=READ, audiences=MANAGE)
def job_show(ctx: Context, data: One) -> dict[str, Any]:
    """A job, and the positions for it."""
    with refusals():
        j = org.job(ctx, data.id)
    return {**shapes.job(j), "positions": shapes.positions(store().positions.of(ctx.container.id, job=j.id))}


@dataclass
class JobDetails:
    title: str | None = None
    description: str | None = None
    responsibilities: str | None = None
    requirements: str | None = None
    family: str | None = None
    level: str | None = None
    pay_min: Decimal | None = None
    pay_max: Decimal | None = None
    currency: str | None = None


@command("positions.job.create", permission=WRITE, audiences=MANAGE)
def job_create(ctx: Context, data: JobDetails) -> dict[str, Any]:
    with refusals():
        return shapes.job(org.create_job(ctx, _given(data)))


@dataclass(kw_only=True)
class UpdateJob(JobDetails):
    id: UUID
    archived: bool | None = None  # no new positions for it


@command("positions.job.update", permission=WRITE, audiences=MANAGE)
def job_update(ctx: Context, data: UpdateJob) -> dict[str, Any]:
    with refusals():
        return shapes.job(org.change_job(ctx, data.id, _given(data)))


# -- positions ------------------------------------------------------------------------------------------------------
@dataclass
class PositionFilter:
    job: UUID | None = None
    unit: UUID | None = None
    reports_to: UUID | None = None
    status: str = ""  # open, frozen or closed; open and frozen unless said
    vacant: bool = False  # open ones with a seat nobody holds


@query("positions.position.list", permission=READ, audiences=MANAGE)
def position_list(ctx: Context, data: PositionFilter) -> dict[str, Any]:
    with refusals():
        if data.status and data.status not in e.STATUSES:
            raise Rejected("status", "invalid_position_status")
    statuses = [data.status] if data.status else [e.OPEN, e.FROZEN]
    found = shapes.positions(store().positions.of(ctx.container.id, job=data.job, unit=data.unit,
                                                  reports_to=data.reports_to, statuses=statuses))
    return {"items": [p for p in found if p["vacant"]] if data.vacant else found}


@query("positions.position.show", permission=READ, audiences=MANAGE)
def position_show(ctx: Context, data: One) -> dict[str, Any]:
    """A position: who holds it, who reports to it, the line above it, its career paths and successors."""
    with refusals():
        p = org.position(ctx, data.id)
        above = org.chain(ctx, p.id)
    paths = store().paths.touching(p.id)
    linked = {x["id"]: x for x in shapes.positions(store().positions.many(
        {q.from_id for q in paths} | {q.to_id for q in paths}), private=False)}
    out = {**shapes.positions([p])[0],
           "reports": shapes.positions(store().positions.of(ctx.container.id, reports_to=p.id)),
           "line": shapes.positions(above, private=False),
           "leads_to": [{"path": q.id, "note": q.note, **linked[q.to_id]} for q in paths if q.from_id == p.id],
           "comes_from": [{"path": q.id, "note": q.note, **linked[q.from_id]} for q in paths if q.to_id == p.id]}
    if allowed(ctx, SUCCESSION):
        out["successors"] = shapes.successors(store().successors.of(p.id))
    return out


@dataclass
class PositionDetails:
    job: UUID | None = None
    title: str | None = None  # its own; the job's unless said
    unit: UUID | None = None  # a department or branch inside the place; the place itself unless said
    reports_to: UUID | None = None
    headcount: int | None = None
    roles: list[str] | None = None  # role codes its holders are given here
    cost_centre: str | None = None


@command("positions.position.create", permission=WRITE, audiences=MANAGE)
def position_create(ctx: Context, data: PositionDetails) -> dict[str, Any]:
    with refusals():
        return shapes.positions([org.create_position(ctx, _given(data))])[0]


@dataclass(kw_only=True)
class UpdatePosition(PositionDetails):
    id: UUID
    status: str | None = None  # open, frozen or closed
    top: bool = False  # reports to nobody


@command("positions.position.update", permission=WRITE, audiences=MANAGE)
def position_update(ctx: Context, data: UpdatePosition) -> dict[str, Any]:
    """Change what was given. New roles are given to its holders and old ones taken back, where a package that
    keeps holders (such as employment) follows ``positions.position.changed``."""
    given = _given(data, ("id", "top"))
    if data.top:
        given["reports_to"] = None
    with refusals():
        return shapes.positions([org.change_position(ctx, data.id, given)])[0]


@dataclass
class Chart:
    depth: int = 12


@query("positions.chart.show", permission=READ, audiences=MANAGE)
def chart_show(ctx: Context, data: Chart) -> dict[str, Any]:
    """The organisation chart: positions not closed, nested under the one each reports to."""
    return {"items": shapes.chart(ctx.container.id, private=True, depth=max(1, min(data.depth, 30)))}


# -- career paths and successors ------------------------------------------------------------------------------------
@dataclass
class PathBetween:
    start: UUID  # the position it leads from
    to: UUID
    note: str = ""


@command("positions.path.add", permission=WRITE, audiences=MANAGE)
def path_add(ctx: Context, data: PathBetween) -> dict[str, Any]:
    """Say a position commonly leads to another. Said again, it stays as it was."""
    with refusals():
        p = org.add_path(ctx, data.start, data.to, data.note)
    return {"id": p.id, "start": p.from_id, "to": p.to_id, "note": p.note}


@command("positions.path.remove", permission=WRITE, audiences=MANAGE)
def path_remove(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        org.remove_path(ctx, data.id)
    return {"removed": True}


@dataclass
class NameSuccessor:
    position: UUID
    person: UUID
    readiness: str = "1_2_years"  # now, 1_2_years or 3_years
    note: str = ""


@command("positions.successor.name", permission=SUCCESSION, audiences=MANAGE)
def successor_name(ctx: Context, data: NameSuccessor) -> dict[str, Any]:
    """Name a member who could take a position on. Named again, their readiness and note change."""
    with refusals():
        return shapes.successors([org.name_successor(ctx, data.position, data.person, data.readiness,
                                                     data.note)])[0]


@command("positions.successor.remove", permission=SUCCESSION, audiences=MANAGE)
def successor_remove(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        org.remove_successor(ctx, data.id)
    return {"removed": True}


OPERATIONS = [job_list, job_show, job_create, job_update, position_list, position_show, position_create,
              position_update, chart_show, path_add, path_remove, successor_name, successor_remove]
