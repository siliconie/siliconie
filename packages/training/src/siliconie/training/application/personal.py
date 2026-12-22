"""A person's data in training: their enrolments everywhere."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    s = store()
    found = s.enrolments.everywhere(person)
    named = {c.id: c.title for c in s.courses.many({x.course_id for x in found})}
    return {"enrolments": [{"place": str(x.container_id), "course": named.get(x.course_id, ""), "status": x.status,
                            "score": str(x.score or ""), "reason": x.reason, "rating": x.rating,
                            "comment": x.comment} for x in found]}


def erase(ctx: Context, person: UUID) -> int:
    """What they wrote goes: why they asked, and their rating's comment. What they completed stays with the place."""
    s = store()
    found = s.enrolments.everywhere(person)
    for x in found:
        if x.added_by == person:
            x.reason = ""
        x.comment = ""
        s.enrolments.save(x)
    return len(found)
