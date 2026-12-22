"""How appraisals are shown in answers."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from siliconie.identity.interface import api as identity

from ..application import cycles
from ..application.ports import store
from ..domain import entities as e


def names(people: Iterable[UUID | None]) -> dict[UUID, str]:
    ids = list(dict.fromkeys(p for p in people if p is not None))
    return {k: a.display_name for k, a in identity.actors(ids).items()} if ids else {}


def cycle(c: e.Cycle, *, counts: bool = False) -> dict[str, Any]:
    out = {"id": c.id, "name": c.name, "start_on": c.start_on, "end_on": c.end_on, "due_on": c.due_on,
           "status": c.status, "kinds": c.kinds, "questions": c.questions, "scale": c.scale, "people": c.people,
           "created_at": c.created_at, "opened_at": c.opened_at, "closed_at": c.closed_at}
    return {**out, **cycles.summary(c)} if counts else out


def reviews(found: list[e.Review], *, answers: bool = True) -> list[dict[str, Any]]:
    who = names([*(r.person_id for r in found), *(r.reviewer_id for r in found)])
    named = {c.id: c.name for c in (store().cycles.get(i) for i in {r.cycle_id for r in found}) if c}
    out = []
    for r in found:
        shown = {"id": r.id, "cycle": r.cycle_id, "cycle_name": named.get(r.cycle_id, ""), "person": r.person_id,
                 "name": who.get(r.person_id, ""), "kind": r.kind, "reviewer": r.reviewer_id,
                 "reviewer_name": who.get(r.reviewer_id, ""), "status": r.status, "rating": r.rating,
                 "submitted_at": r.submitted_at, "acknowledged_at": r.acknowledged_at}
        if answers:
            shown.update({"answers": r.answers, "goals": r.goals, "response": r.response})
        out.append(shown)
    return out


def review(r: e.Review) -> dict[str, Any]:
    c = store().cycles.get(r.cycle_id)
    return {**reviews([r])[0], "questions": c.questions if c else [], "scale": c.scale if c else 5}


def feedbacks(found: list[e.Feedback]) -> list[dict[str, Any]]:
    who = names([*(f.from_id for f in found), *(f.to_id for f in found)])
    return [{"id": f.id, "from": f.from_id, "from_name": who.get(f.from_id, ""), "to": f.to_id,
             "to_name": who.get(f.to_id, ""), "kind": f.kind, "text": f.text, "to_manager": f.to_manager,
             "created_at": f.created_at} for f in found]


def plans(found: list[e.Plan]) -> list[dict[str, Any]]:
    who = names([*(p.person_id for p in found), *(p.manager_id for p in found)])
    return [{"id": p.id, "person": p.person_id, "name": who.get(p.person_id, ""), "manager": p.manager_id,
             "manager_name": who.get(p.manager_id, ""), "reason": p.reason, "start_on": p.start_on,
             "end_on": p.end_on, "items": p.items, "status": p.status, "outcome": p.outcome,
             "acknowledged_at": p.acknowledged_at, "created_at": p.created_at, "closed_at": p.closed_at}
            for p in found]
