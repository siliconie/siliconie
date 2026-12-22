"""A place's jobs and positions, its chart, career paths and successors."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import PositionChanged, PositionCreated
from .ports import as_uuid, now, store


# -- jobs -----------------------------------------------------------------------------------------------------------
def job(ctx: Context, job_id: Any) -> e.Job:
    found = store().jobs.get(as_uuid(job_id, "job") or new_id())
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_job")
    return found


def _job_apply(j: e.Job, given: dict[str, Any]) -> None:
    if "title" in given:
        j.title = rules.text(given["title"], "title", 120, needed=True)
    for name in ("description", "responsibilities", "requirements"):
        if name in given:
            setattr(j, name, rules.long_text(given[name], name))
    for name in ("family", "level"):
        if name in given:
            setattr(j, name, rules.text(given[name], name, 60))
    if "pay_min" in given:
        j.pay_min = rules.pay(given["pay_min"], "pay_min")
    if "pay_max" in given:
        j.pay_max = rules.pay(given["pay_max"], "pay_max")
    if "currency" in given:
        j.currency = rules.currency(given["currency"])
    if "archived" in given:
        j.archived = bool(given["archived"])
    rules.pay_range(j)


def create_job(ctx: Context, given: dict[str, Any]) -> e.Job:
    j = e.Job(id=new_id(), container_id=ctx.container.id, title="", created_at=now(), updated_at=now())
    _job_apply(j, {"title": "", **given})
    store().jobs.add(j)
    return j


def change_job(ctx: Context, job_id: Any, given: dict[str, Any]) -> e.Job:
    j = job(ctx, job_id)
    _job_apply(j, given)
    j.updated_at = now()
    store().jobs.save(j)
    return j


# -- positions ------------------------------------------------------------------------------------------------------
def position(ctx: Context, position_id: Any) -> e.Position:
    found = store().positions.get(as_uuid(position_id, "position") or new_id())
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_position")
    return found


def _unit(ctx: Context, value: Any) -> UUID | None:
    """The place itself (None), or a department or branch inside it."""
    unit = as_uuid(value, "unit")
    if unit is None or unit == ctx.container.id:
        return None
    if ctx.container.id not in {a.id for a in containers.ancestors(unit)}:
        raise Rejected("unit", "unit_not_inside")
    return unit


def _apply(ctx: Context, p: e.Position, given: dict[str, Any]) -> None:
    if "job" in given:
        j = job(ctx, given["job"])
        if j.archived:
            raise Refused("job_archived")
        p.job_id = j.id
    if "title" in given:
        p.title = rules.text(given["title"], "title", 120)
    if "unit" in given:
        p.unit_id = _unit(ctx, given["unit"])
    if "reports_to" in given:
        boss = as_uuid(given["reports_to"], "reports_to")
        if boss is not None:
            position(ctx, boss)
            rules.no_loop(p.id, boss, lambda x: getattr(store().positions.get(x), "reports_to_id", None))
        p.reports_to_id = boss
    if "headcount" in given:
        p.headcount = rules.headcount(given["headcount"])
    if "roles" in given:
        p.roles = rules.roles(given["roles"])
    if "cost_centre" in given:
        p.cost_centre = rules.text(given["cost_centre"], "cost_centre", 40)
    if "status" in given:
        p.status = rules.status(given["status"])


def create_position(ctx: Context, given: dict[str, Any]) -> e.Position:
    if not given.get("job"):
        raise Rejected("job", "required")
    p = e.Position(id=new_id(), container_id=ctx.container.id, job_id=new_id(), created_at=now(), updated_at=now())
    _apply(ctx, p, given)
    store().positions.add(p)
    ctx.emit(PositionCreated(position=p.id, container=p.container_id, job=p.job_id))
    return p


def change_position(ctx: Context, position_id: Any, given: dict[str, Any]) -> e.Position:
    position(ctx, position_id)
    p = store().positions.locked(as_uuid(position_id, "position"))
    before = (p.status, p.roles, p.reports_to_id, p.headcount)
    _apply(ctx, p, given)
    p.updated_at = now()
    store().positions.save(p)
    if (p.status, p.roles, p.reports_to_id, p.headcount) != before:
        ctx.emit(PositionChanged(position=p.id, container=p.container_id, status=p.status, roles=p.roles,
                                 reports_to=p.reports_to_id))
    return p


def chain(ctx: Context, position_id: Any) -> list[e.Position]:
    """Who it reports to, then theirs, up to the top."""
    p, out, seen = position(ctx, position_id), [], set()
    at = p.reports_to_id
    while at is not None and at not in seen:
        seen.add(at)
        boss = store().positions.get(at)
        if boss is None:
            break
        out.append(boss)
        at = boss.reports_to_id
    return out


# -- career paths and successors ------------------------------------------------------------------------------------
def add_path(ctx: Context, from_id: Any, to_id: Any, note: Any) -> e.Path:
    a, b = position(ctx, from_id), position(ctx, to_id)
    if a.id == b.id:
        raise Rejected("to", "path_to_itself")
    found = store().paths.find(a.id, b.id)
    if found is not None:
        return found
    path = e.Path(id=new_id(), container_id=ctx.container.id, from_id=a.id, to_id=b.id,
                  note=rules.text(note, "note", 500))
    store().paths.add(path)
    return path


def remove_path(ctx: Context, path_id: Any) -> None:
    found = store().paths.get(as_uuid(path_id, "id") or new_id())
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_path")
    store().paths.remove(found.id)


def name_successor(ctx: Context, position_id: Any, person: Any, readiness: Any, note: Any) -> e.Successor:
    """Name a person who could take the position on; named again, their readiness and note change."""
    p = position(ctx, position_id)
    who = as_uuid(person, "person")
    if who is None or not containers.is_member(who, ctx.container.id, through_ancestors=True):
        raise Rejected("person", "successor_not_a_member")
    found = store().successors.find(p.id, who)
    if found is None:
        found = e.Successor(id=new_id(), position_id=p.id, person_id=who, created_at=now())
        found.readiness, found.note = rules.readiness(readiness), rules.long_text(note, "note", 2000)
        store().successors.add(found)
    else:
        found.readiness, found.note = rules.readiness(readiness), rules.long_text(note, "note", 2000)
        store().successors.save(found)
    return found


def remove_successor(ctx: Context, successor_id: Any) -> None:
    found = store().successors.get(as_uuid(successor_id, "id") or new_id())
    if found is None:
        raise Refused("no_such_successor")
    position(ctx, found.position_id)
    store().successors.remove(found.id)
