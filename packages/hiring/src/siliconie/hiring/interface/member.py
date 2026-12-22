"""Interviewers (``member``): the interviews they hold, and their verdicts."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import interviews
from ..application.ports import refusals, store
from . import shapes

MEMBER = ["member"]
INTERVIEW = "hiring.interview"
PERMISSIONS = [INTERVIEW]


@query("hiring.interviews.mine", permission=INTERVIEW, audiences=MEMBER)
def interviews_mine(ctx: Context) -> dict[str, Any]:
    """Interviews you hold here: who, what for, and the answers they gave when applying."""
    out = []
    for i in store().interviews.of_interviewer(ctx.container.id, ctx.actor.id):
        a = store().applications.get(i.application_id)
        c = store().candidates.get(a.candidate_id)
        o = store().openings.get(a.opening_id)
        out.append({**shapes.interview(i, all_feedback=False, me=str(ctx.actor.id)), "name": c.name,
                    "title": o.title, "stage": a.stage, "answers": a.answers, "links": c.links,
                    "cover_note": a.cover_note})
    return {"items": out}


@dataclass
class Verdict:
    id: UUID
    verdict: str  # strong_yes, yes, no or strong_no
    note: str = ""


@command("hiring.interviews.feedback", permission=INTERVIEW, audiences=MEMBER)
def interviews_feedback(ctx: Context, data: Verdict) -> dict[str, Any]:
    """Your verdict, which you may change until the interview is marked held. Others' stay hidden until then."""
    with refusals():
        i = interviews.feedback(ctx, data.id, data.verdict, data.note)
    return shapes.interview(i, all_feedback=False, me=str(ctx.actor.id))


OPERATIONS = [interviews_mine, interviews_feedback]
