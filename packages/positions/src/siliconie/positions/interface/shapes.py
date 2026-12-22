"""How jobs and positions are shown in answers."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.identity.interface import api as identity

from ..application.ports import holders, store
from ..domain import entities as e


def names(people: Iterable[UUID | None]) -> dict[UUID, str]:
    ids = list(dict.fromkeys(p for p in people if p is not None))
    return {k: a.display_name for k, a in identity.actors(ids).items()} if ids else {}


def job(j: e.Job) -> dict[str, Any]:
    return {"id": j.id, "title": j.title, "description": j.description, "responsibilities": j.responsibilities,
            "requirements": j.requirements, "family": j.family, "level": j.level, "pay_min": j.pay_min,
            "pay_max": j.pay_max, "currency": j.currency, "archived": j.archived}


def positions(found: list[e.Position], *, private: bool = True) -> list[dict[str, Any]]:
    """With their job's title, unit name and holders. ``private``: also their roles and cost centre."""
    jobs = {j.id: j for j in store().jobs.many({p.job_id for p in found})}
    held = holders([p.id for p in found])
    people = names(x for ids in held.values() for x in ids)
    units = containers.names({p.unit_id for p in found if p.unit_id})
    out = []
    for p in found:
        j = jobs.get(p.job_id)
        here = held.get(p.id, [])
        shown = {"id": p.id, "title": p.title or (j.title if j else ""), "job": p.job_id,
                 "job_title": j.title if j else "", "level": j.level if j else "", "unit": p.unit_id,
                 "unit_name": units.get(p.unit_id, ""), "reports_to": p.reports_to_id, "status": p.status,
                 "headcount": p.headcount, "holders": [{"id": h, "name": people.get(h, "")} for h in here],
                 "vacant": max(0, p.headcount - len(here)) if p.status == e.OPEN else 0}
        if private:
            shown.update({"roles": p.roles, "cost_centre": p.cost_centre, "created_at": p.created_at})
        out.append(shown)
    return out


def successors(found: list[e.Successor]) -> list[dict[str, Any]]:
    who = names(s.person_id for s in found)
    return [{"id": s.id, "person": s.person_id, "name": who.get(s.person_id, ""), "readiness": s.readiness,
             "note": s.note} for s in found]


def chart(place: UUID, *, private: bool, depth: int = 12) -> list[dict[str, Any]]:
    """Every position not closed, nested under the one it reports to."""
    found = store().positions.of(place, statuses=[e.OPEN, e.FROZEN])
    shown = {x["id"]: {**x, "reports": []} for x in positions(found, private=private)}
    tops = []
    for x in shown.values():
        boss = shown.get(x["reports_to"])
        (boss["reports"] if boss is not None else tops).append(x)

    def cut(nodes: list[dict[str, Any]], left: int) -> list[dict[str, Any]]:
        return [{**n, "reports": cut(n["reports"], left - 1) if left > 1 else []} for n in nodes]

    return cut(tops, depth)
