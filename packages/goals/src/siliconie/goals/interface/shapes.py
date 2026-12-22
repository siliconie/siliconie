"""How goals are shown in answers."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.identity.interface import api as identity

from ..application.ports import store
from ..domain import entities as e
from ..domain import rules


def names(people: Iterable[UUID | None]) -> dict[UUID, str]:
    ids = list(dict.fromkeys(p for p in people if p is not None))
    return {k: a.display_name for k, a in identity.actors(ids).items()} if ids else {}


def goals(found: list[e.Goal]) -> list[dict[str, Any]]:
    who = names([*(g.person_id for g in found), *(g.agreed_by for g in found)])
    parents = {p.id: p for p in store().goals.many({g.parent_id for g in found if g.parent_id})}
    places = containers.names({p.container_id for p in parents.values()})
    out = []
    for g in found:
        p = parents.get(g.parent_id)
        out.append({"id": g.id, "title": g.title, "person": g.person_id, "name": who.get(g.person_id, ""),
                    "parent": g.parent_id, "parent_title": p.title if p else "",
                    "parent_place": places.get(p.container_id, "") if p else "", "description": g.description,
                    "start_on": g.start_on, "due_on": g.due_on, "status": g.status, "visibility": g.visibility,
                    "weight": g.weight, "progress": g.progress, "manual": g.manual, "confidence": g.confidence,
                    "agreed_by_name": who.get(g.agreed_by, ""), "agreed_at": g.agreed_at,
                    "created_at": g.created_at, "closed_at": g.closed_at})
    return out


def measure(m: e.Measure) -> dict[str, Any]:
    return {"id": m.id, "title": m.title, "kind": m.kind, "start": m.start, "target": m.target,
            "current": m.current, "unit": m.unit, "weight": m.weight, "progress": rules.measured(m)}


def full(g: e.Goal) -> dict[str, Any]:
    checkins = store().checkins.of(g.id)
    who = names(c.by for c in checkins)
    return {**goals([g])[0], "measures": [measure(m) for m in store().measures.of(g.id)],
            "under": goals(store().goals.children(g.id)),
            "checkins": [{"id": c.id, "by_name": who.get(c.by, ""), "at": c.at, "progress": c.progress,
                          "confidence": c.confidence, "note": c.note, "values": c.values} for c in checkins]}
