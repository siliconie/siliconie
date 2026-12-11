"""How form's records are shown in answers."""
from __future__ import annotations

from typing import Any

from ..domain.entities import Form, Response, Version


def brief(f: Form) -> dict[str, Any]:
    return {"id": f.id, "title": f.title, "status": f.status, "version": f.version, "audience": f.audience,
            "responses": f.responses, "created_by": f.created_by, "created_at": f.created_at,
            "updated_at": f.updated_at, "published_at": f.published_at}


def settings(f: Form) -> dict[str, Any]:
    return {"audience": f.audience, "one_per_person": f.one_per_person, "editable": f.editable,
            "closes_at": f.closes_at, "max_responses": f.max_responses, "confirmation": f.confirmation}


def form(f: Form, actions: list[str] | None = None) -> dict[str, Any]:
    return {**brief(f), "description": f.description, "revision": f.revision, "sections": f.sections,
            "questions": f.questions, "settings": settings(f), "actions": actions or []}


def response(r: Response) -> dict[str, Any]:
    return {"id": r.id, "version": r.version, "respondent": r.respondent_id, "answers": r.answers,
            "submitted_at": r.submitted_at, "updated_at": r.updated_at, "payment_status": r.payment_status}


def to_answer(f: Form, v: Version, taking: str | None, earlier: Response | None, answered: bool,
              files: dict[str, Any] | None = None) -> dict[str, Any]:
    """A form as the person answering it sees it: no counts, no draft, nobody's answers but their own."""
    return {"id": f.id, "title": f.title, "description": f.description, "version": v.number,
            "sections": v.sections, "questions": v.questions, "taking": taking is None, "reason": taking or "",
            "audience": f.audience, "one_per_person": f.one_per_person, "editable": f.editable,
            "closes_at": f.closes_at, "answered": answered,
            "earlier": {"answers": earlier.answers, "files": files or {}, "submitted_at": earlier.submitted_at,
                        "updated_at": earlier.updated_at, "payment_status": earlier.payment_status}
            if earlier else None}
