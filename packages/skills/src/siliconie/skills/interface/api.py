"""For other packages, such as hiring and training: what a target needs and how a person fits it.

    from siliconie.skills.interface import api as skills

    skills.needs("position", position_id)        # [{"skill", "name", "level", "required"}]
    skills.fit(place, person, "position", position_id)   # {"score", "ready", "needs": [...]}
    skills.hold(ctx, person, skill, level)       # after a course: say they hold it, confirmed
    skills.known(ctx, skill)                     # whether the place has it, not archived
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from ..application import catalogue
from ..application.ports import store
from ..domain import rules
from ..domain.errors import Rejected


def needs(target_type: str, target_id: Any) -> list[dict[str, Any]]:
    found = store().needs.of(target_type, str(target_id))
    names = {s.id: s.name for s in store().skills.many({n.skill_id for n in found})}
    return [{"skill": n.skill_id, "name": names.get(n.skill_id, ""), "level": n.level, "required": n.required}
            for n in found]


def fit(place: UUID, person: UUID, target_type: str, target_id: Any) -> dict[str, Any]:
    out = rules.fit(store().needs.of(target_type, str(target_id)), catalogue.levels_of(place, person))
    return {"score": out["score"], "ready": out["ready"],
            "needs": [{"skill": r["need"].skill_id, "level": r["need"].level, "have": r["have"], "state": r["state"]}
                      for r in out["rows"]]}


def hold(ctx: Context, person: UUID, skill: UUID, level: int, evidence: str = "") -> None:
    """Say a member holds a skill at a level, confirmed: as a training package does when a course is passed. A
    higher level they hold already stays."""
    skill = skill if isinstance(skill, UUID) else UUID(str(skill))
    have = catalogue.levels_of(ctx.container.id, person).get(skill, 0)
    if have < level:
        catalogue.hold(ctx, person, {"skill": skill, "level": level, "evidence": evidence}, verify=True)


def known(ctx: Context, skill: Any) -> bool:
    try:
        catalogue.skill(ctx, skill, usable=True)
    except Rejected:
        return False
    return True
