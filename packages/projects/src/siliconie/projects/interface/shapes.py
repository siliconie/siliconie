"""How projects are shown in answers."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from siliconie.identity.interface import api as identity
from siliconie.tasks.interface import api as tasks

from ..application.ports import store
from ..domain import entities as e


def names(people: Iterable[UUID | None]) -> dict[UUID, str]:
    ids = list(dict.fromkeys(p for p in people if p is not None))
    return {k: a.display_name for k, a in identity.actors(ids).items()} if ids else {}


def brief(p: e.Project, role: str | None = None) -> dict[str, Any]:
    out = {"id": p.id, "name": p.name, "code": p.code, "status": p.status, "priority": p.priority,
           "start_on": p.start_on, "end_on": p.end_on,
           "progress": tasks.summary(p.container_id, e.KIND, p.id)["progress"]}
    if role is not None:
        out["my_role"] = role
    return out


def project(p: e.Project, role: str | None = None) -> dict[str, Any]:
    s = store()
    team = s.members.of(p.id)
    risks = s.risks.of(p.id)
    who = names([*(x.person_id for x in team), *(r.owner_id for r in risks), *(r.raised_by for r in risks)])
    work = tasks.summary(p.container_id, e.KIND, p.id)
    spent = s.costs.total(p.id)
    return {**brief(p, role), "description": p.description, "goals": p.goals, "created_at": p.created_at,
            "closed_at": p.closed_at,
            "team": [{"person": x.person_id, "name": who.get(x.person_id, ""), "role": x.role} for x in team],
            "milestones": [{"id": m.id, "title": m.title, "due_on": m.due_on, "status": m.status,
                            "reached_at": m.reached_at} for m in s.milestones.of(p.id)],
            "risks": [risk(r, who) for r in risks],
            "tasks": work,
            "hours": round(work["minutes"] / 60, 1),
            "budget": {"amount": p.budget, "currency": p.currency, "spent": spent,
                       "left": (p.budget - spent) if p.budget is not None else None,
                       "over": p.budget is not None and spent > p.budget}}


def risk(r: e.Risk, who: dict[UUID, str] | None = None) -> dict[str, Any]:
    who = who if who is not None else names([r.owner_id, r.raised_by])
    return {"id": r.id, "kind": r.kind, "title": r.title, "description": r.description, "impact": r.impact,
            "likelihood": r.likelihood, "status": r.status, "plan": r.plan,
            "owner": {"id": r.owner_id, "name": who.get(r.owner_id, "")} if r.owner_id else None,
            "raised_by": who.get(r.raised_by, ""), "raised_at": r.raised_at, "resolved_at": r.resolved_at}


def cost(c: e.Cost) -> dict[str, Any]:
    return {"id": c.id, "description": c.description, "amount": c.amount, "on": c.on, "category": c.category}
