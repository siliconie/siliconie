"""A person's data in skills: the skills they hold, everywhere."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    held = store().holdings.everywhere(person)
    names = {s.id: s.name for s in store().skills.many({h.skill_id for h in held})}
    return {"skills": [{"place": str(h.container_id), "skill": names.get(h.skill_id, ""), "level": h.level,
                        "since": str(h.since or ""), "evidence": h.evidence, "verified": h.verified_at is not None}
                       for h in held]}


def erase(ctx: Context, person: UUID) -> int:
    held = store().holdings.everywhere(person)
    for h in held:
        store().holdings.remove(h.id)
    return len(held)
