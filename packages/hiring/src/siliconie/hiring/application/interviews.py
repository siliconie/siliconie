"""Interviews: scheduled with interviewers, each giving a verdict, scored on the opening's scorecard."""
from __future__ import annotations

from datetime import timedelta
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .applications import application
from .events import Scheduled
from .ports import as_uuid, now, scorecards, store


def interview(ctx: Context, interview_id: Any, *, lock: bool = False) -> e.Interview:
    key = as_uuid(interview_id, "id") or new_id()
    found = (store().interviews.locked if lock else store().interviews.get)(key)
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_interview")
    return found


def is_interviewer(ctx: Context, i: e.Interview) -> bool:
    return str(ctx.actor.id) in i.interviewers


def _people(ctx: Context, given: Any) -> list[str]:
    if not isinstance(given, list) or not 1 <= len(given) <= 10:
        raise Rejected("interviewers", "invalid_interviewers")
    out = []
    for x in given:
        who = as_uuid(x, "interviewers")
        if not containers.is_member(who, ctx.container.id, through_ancestors=True):
            raise Rejected("interviewers", "hiring_not_a_member")
        if str(who) not in out:
            out.append(str(who))
    return out


def schedule(ctx: Context, application_id: Any, given: dict[str, Any]) -> e.Interview:
    a = application(ctx, application_id)
    if a.status != e.ACTIVE:
        raise Refused("application_closed")
    starts = given.get("starts_at")
    if starts is None:
        raise Rejected("starts_at", "required")
    minutes = given.get("minutes", 60)
    if not isinstance(minutes, int) or not 5 <= minutes <= 480:
        raise Rejected("minutes", "invalid_minutes")
    kind = given.get("kind") or "in_person"
    if kind not in e.INTERVIEW_KINDS:
        raise Rejected("kind", "invalid_interview_kind")
    i = e.Interview(id=new_id(), container_id=a.container_id, application_id=a.id, starts_at=starts,
                    ends_at=starts + timedelta(minutes=minutes), kind=kind,
                    where=rules.text(given.get("where"), "where", 500),
                    interviewers=_people(ctx, given.get("interviewers")), created_at=now())
    o = store().openings.get(a.opening_id)
    c = store().candidates.get(a.candidate_id)
    sc = scorecards()
    if sc is not None and o.criteria:
        i.sheet_id = sc.start(ctx, i.id, f"{o.title}: {c.name}", c.name, o.criteria,
                              [UUID(x) for x in i.interviewers])
    store().interviews.add(i)
    ctx.emit(Scheduled(interview=i.id, container=i.container_id, interviewers=list(i.interviewers)))
    return i


def feedback(ctx: Context, interview_id: Any, verdict: Any, note: Any) -> e.Interview:
    """An interviewer's verdict on the candidate, which they may change until the interview is done."""
    i = interview(ctx, interview_id, lock=True)
    if not is_interviewer(ctx, i):
        raise Refused("no_such_interview")
    if i.status != e.SCHEDULED:
        raise Refused("interview_finished")
    if verdict not in e.VERDICTS:
        raise Rejected("verdict", "invalid_verdict")
    mine = {"by": str(ctx.actor.id), "verdict": verdict, "note": rules.text(note, "note", 5000),
            "at": now().isoformat()}
    i.feedback = [f for f in i.feedback if f["by"] != mine["by"]] + [mine]
    store().interviews.save(i)
    return i


def complete(ctx: Context, interview_id: Any) -> e.Interview:
    i = interview(ctx, interview_id, lock=True)
    if i.status != e.SCHEDULED:
        raise Refused("interview_finished")
    sc = scorecards()
    if i.sheet_id is not None and sc is not None:
        i.score = sc.finish(ctx, i.sheet_id)
    i.status = e.DONE
    store().interviews.save(i)
    return i


def cancel(ctx: Context, interview_id: Any, reason: Any) -> e.Interview:
    i = interview(ctx, interview_id, lock=True)
    if i.status != e.SCHEDULED:
        raise Refused("interview_finished")
    said = rules.text(reason, "reason", 1000, needed=True)
    sc = scorecards()
    if i.sheet_id is not None and sc is not None:
        sc.drop(ctx, i.sheet_id, said)
    i.status = e.CANCELLED
    store().interviews.save(i)
    return i
