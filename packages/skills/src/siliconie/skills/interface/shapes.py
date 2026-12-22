"""How skills are shown in answers."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from siliconie.identity.interface import api as identity

from ..application.ports import store
from ..domain import entities as e
from ..domain import rules


def names(people: Iterable[UUID | None]) -> dict[UUID, str]:
    ids = list(dict.fromkeys(p for p in people if p is not None))
    return {k: a.display_name for k, a in identity.actors(ids).items()} if ids else {}


def skill(s: e.Skill) -> dict[str, Any]:
    return {"id": s.id, "name": s.name, "category": s.category, "description": s.description,
            "archived": s.archived}


def held(found: list[e.Held]) -> list[dict[str, Any]]:
    skills = {s.id: s for s in store().skills.many({h.skill_id for h in found})}
    who = names([*(h.person_id for h in found), *(h.verified_by for h in found)])
    return [{"id": h.id, "person": h.person_id, "name": who.get(h.person_id, ""), "skill": h.skill_id,
             "skill_name": skills[h.skill_id].name if h.skill_id in skills else "",
             "category": skills[h.skill_id].category if h.skill_id in skills else "", "level": h.level,
             "level_name": e.LEVELS[h.level], "since": h.since, "evidence": h.evidence,
             "verified": h.verified_at is not None, "verified_by_name": who.get(h.verified_by, ""),
             "verified_at": h.verified_at} for h in found]


def needs(found: list[e.Need]) -> list[dict[str, Any]]:
    skills = {s.id: s for s in store().skills.many({n.skill_id for n in found})}
    return [{"id": n.id, "skill": n.skill_id, "skill_name": skills[n.skill_id].name if n.skill_id in skills else "",
             "level": n.level, "level_name": e.LEVELS[n.level], "required": n.required} for n in found]


def fit(found: list[e.Need], levels: dict[UUID, int]) -> dict[str, Any]:
    out = rules.fit(found, levels)
    shown = needs([r["need"] for r in out["rows"]])
    for row, s in zip(out["rows"], shown):
        s.update({"have": row["have"], "state": row["state"]})
    return {"needs": shown, "score": out["score"], "ready": out["ready"]}
