"""A person's data in appraisals: reviews about them and by them, feedback, and plans, everywhere."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    s = store()
    return {"reviews": [{"place": str(r.container_id), "kind": r.kind, "about_you": r.person_id == person,
                         "status": r.status, "answers": r.answers, "rating": str(r.rating or ""),
                         "response": r.response} for r in s.reviews.everywhere(person)],
            "feedback": [{"place": str(f.container_id), "given": f.from_id == person, "kind": f.kind,
                          "text": f.text} for f in s.feedbacks.everywhere(person)],
            "plans": [{"place": str(p.container_id), "reason": p.reason, "items": p.items, "status": p.status,
                       "outcome": p.outcome} for p in s.plans.everywhere(person)]}


def erase(ctx: Context, person: UUID) -> int:
    """What they wrote goes: their answers in reviews they wrote of others, their responses, and feedback they gave.
    Reviews and plans about them stay with the place, as its record."""
    s = store()
    done = 0
    for r in s.reviews.everywhere(person):
        if r.reviewer_id == person and r.person_id != person:
            r.answers = {k: v for k, v in r.answers.items() if isinstance(v, int)}
        if r.person_id == person:
            r.response = ""
        s.reviews.save(r)
        done += 1
    for f in s.feedbacks.everywhere(person):
        if f.from_id == person:
            f.text = ""
            s.feedbacks.save(f)
            done += 1
    return done
