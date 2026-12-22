"""How hiring is shown in answers."""
from __future__ import annotations

from typing import Any

from ..application import offers as offering
from ..application import openings
from ..application.ports import store
from ..domain import entities as e


def opening(o: e.Opening, *, counts: bool = False) -> dict[str, Any]:
    out = {"id": o.id, "title": o.title, "position": o.position_id, "description": o.description,
           "location": o.location, "employment_type": o.employment_type, "headcount": o.headcount,
           "status": o.status, "public": o.public, "closes_on": o.closes_on, "stages": o.stages,
           "criteria": o.criteria, "questions": o.questions, "hiring_manager": o.hiring_manager_id,
           "pay_min": o.pay_min, "pay_max": o.pay_max, "currency": o.currency, "created_at": o.created_at,
           "opened_at": o.opened_at}
    return {**out, **openings.summary(o)} if counts else out


def job(o: e.Opening) -> dict[str, Any]:
    """An opening as anyone sees it on a jobs page."""
    return {"id": o.id, "place": o.container_id, "title": o.title, "description": o.description,
            "location": o.location, "employment_type": o.employment_type, "closes_on": o.closes_on,
            "questions": o.questions, "pay_min": o.pay_min, "pay_max": o.pay_max, "currency": o.currency,
            "open": openings.is_open(o)}


def candidate(c: e.Candidate) -> dict[str, Any]:
    return {"id": c.id, "name": c.name, "email": c.email, "phone": c.phone, "person": c.person_id,
            "source": c.source, "links": c.links, "note": c.note, "created_at": c.created_at}


def applications(found: list[e.Application]) -> list[dict[str, Any]]:
    people = {c.id: c for c in store().candidates.many({a.candidate_id for a in found})}
    jobs = {o.id: o for o in store().openings.many({a.opening_id for a in found})}
    return [{"id": a.id, "opening": a.opening_id, "title": jobs[a.opening_id].title if a.opening_id in jobs else "",
             "candidate": a.candidate_id, "name": people[a.candidate_id].name if a.candidate_id in people else "",
             "email": people[a.candidate_id].email if a.candidate_id in people else "", "stage": a.stage,
             "status": a.status, "applied_at": a.applied_at, "closed_at": a.closed_at} for a in found]


def interview(i: e.Interview, *, all_feedback: bool = True, me: str = "") -> dict[str, Any]:
    shown = i.feedback if all_feedback or i.status != e.SCHEDULED else [f for f in i.feedback if f["by"] == me]
    return {"id": i.id, "application": i.application_id, "starts_at": i.starts_at, "ends_at": i.ends_at,
            "kind": i.kind, "where": i.where, "interviewers": i.interviewers, "status": i.status,
            "scorecard": i.sheet_id, "score": i.score, "feedback": shown}


def offer(x: e.Offer) -> dict[str, Any]:
    return {"id": x.id, "application": x.application_id, "pay": x.pay, "currency": x.currency,
            "start_on": x.start_on, "expires_on": x.expires_on, "terms": x.terms, "status": x.status,
            "sent_at": x.sent_at, "answered_at": x.answered_at, "answer_note": x.answer_note}


def application(a: e.Application, *, offers: bool) -> dict[str, Any]:
    out = {**applications([a])[0], "answers": a.answers, "cover_note": a.cover_note, "reason": a.reason,
           "history": a.history, "candidate_details": candidate(store().candidates.get(a.candidate_id)),
           "interviews": [interview(i) for i in store().interviews.of_application(a.id)]}
    if offers:
        out["offers"] = [offer(x) for x in offering.of_application(a.id)]
    return out


def mine(a: e.Application) -> dict[str, Any]:
    """An application as the candidate sees it: no notes, scores or verdicts."""
    o = store().openings.get(a.opening_id)
    return {"id": a.id, "place": a.container_id, "opening": a.opening_id, "title": o.title if o else "",
            "stage": a.stage, "status": a.status, "applied_at": a.applied_at,
            "interviews": [{"id": i.id, "starts_at": i.starts_at, "ends_at": i.ends_at, "kind": i.kind,
                            "where": i.where, "status": i.status} for i in store().interviews.of_application(a.id)],
            "offers": [offer(x) for x in offering.of_application(a.id) if x.status != e.DRAFT]}
