"""How academics' records are shown in answers."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from siliconie.identity.interface import api as identity

from ..application.ports import store
from ..domain import entities as e


def names(people: Iterable[UUID | None]) -> dict[UUID, str]:
    ids = list(dict.fromkeys(p for p in people if p is not None))
    return {k: a.display_name for k, a in identity.actors(ids).items()} if ids else {}


def period(p: e.Period) -> dict[str, Any]:
    return {"id": p.id, "name": p.name, "kind": p.kind, "year": p.parent_id, "start_on": p.start_on,
            "end_on": p.end_on, "status": p.status}


def programme(p: e.Programme) -> dict[str, Any]:
    return {"id": p.id, "code": p.code, "name": p.name, "description": p.description, "level": p.level,
            "stages": p.stages, "stage_label": p.stage_label, "active": p.active}


def subject(s: e.Subject) -> dict[str, Any]:
    return {"id": s.id, "code": s.code, "name": s.name, "description": s.description, "active": s.active}


def curriculum(p: e.Programme) -> dict[str, Any]:
    entries = store().entries.of(p.id)
    subjects = {s.id: s for s in store().subjects.many({x.subject_id for x in entries})}
    stages = []
    for stage in range(1, p.stages + 1):
        here = [x for x in entries if x.stage == stage]
        stages.append({"stage": stage, "name": f"{p.stage_label} {stage}".strip(), "subjects": [
            {"id": x.id, "subject": x.subject_id, "code": subjects[x.subject_id].code if x.subject_id in subjects
             else "", "name": subjects[x.subject_id].name if x.subject_id in subjects else "",
             "required": x.required, "credits": x.credits, "prerequisites": x.prerequisites} for x in here]})
    return {**programme(p), "curriculum": stages}


def classes(found: list[e.ClassGroup]) -> list[dict[str, Any]]:
    who = names(c.teacher_id for c in found)
    periods = {p.id: p for p in store().periods.many({c.period_id for c in found})}
    progs = {p.id: p for p in store().programmes.many({c.programme_id for c in found})}
    return [{"id": c.id, "name": c.name, "label": c.label, "period": c.period_id,
             "period_name": periods[c.period_id].name if c.period_id in periods else "",
             "programme": c.programme_id, "programme_name": progs[c.programme_id].name if c.programme_id in progs
             else "", "stage": c.stage, "teacher": c.teacher_id, "teacher_name": who.get(c.teacher_id, ""),
             "capacity": c.capacity, "room": c.room, "active": c.active} for c in found]


def teachings(found: list[e.Teaching]) -> list[dict[str, Any]]:
    who = names(t.teacher_id for t in found)
    subjects = {s.id: s for s in store().subjects.many({t.subject_id for t in found})}
    return [{"id": t.id, "class": t.class_id, "subject": t.subject_id,
             "code": subjects[t.subject_id].code if t.subject_id in subjects else "",
             "name": subjects[t.subject_id].name if t.subject_id in subjects else "", "teacher": t.teacher_id,
             "teacher_name": who.get(t.teacher_id, ""), "hours": t.hours} for t in found]


def full_class(c: e.ClassGroup) -> dict[str, Any]:
    return {**classes([c])[0], "subjects": teachings(store().teachings.of(c.id))}
