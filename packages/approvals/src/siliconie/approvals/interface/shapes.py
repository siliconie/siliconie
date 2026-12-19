"""How approvals' records are shown. People are shown with their names."""
from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.identity.interface import api as identity

from ..domain import entities as e

BATCH = 500


def names(people: Iterable[UUID | None]) -> dict[UUID, str]:
    ids = list(dict.fromkeys(p for p in people if p is not None))
    found: dict[UUID, str] = {}
    for at in range(0, len(ids), BATCH):
        found |= {k: a.display_name for k, a in identity.actors(ids[at:at + BATCH]).items()}
    return found


def _who(person: UUID | None, known: dict[UUID, str]) -> dict[str, Any] | None:
    return None if person is None else {"id": person, "name": known.get(person, "")}


def _money(value: Decimal | None) -> str | None:
    return None if value is None else f"{value:.2f}"


def _step(s: e.Step, known: dict[UUID, str]) -> dict[str, Any]:
    return {"title": s.title, "roles": s.roles, "people": [_who(p, known) for p in s.people], "needed": s.needed,
            "above": _money(s.above)}


def flow(subject_type: str, steps: list[e.Step], found: e.Flow | None, here: UUID, short: list[int]) -> dict[str, Any]:
    """The flow that counts: ``source`` is ``here``, ``above`` (a place further up) or ``usual`` (none was set).
    ``short`` names steps that too few people could decide now."""
    known = names([p for s in steps for p in s.people])
    source = "usual" if found is None else "here" if found.container_id == here else "above"
    return {"subject_type": subject_type, "source": source, "place": found.container_id if found else None,
            "steps": [_step(s, known) for s in steps], "currency": (found.currency or None) if found else None,
            "fixed": bool(found and found.fixed), "updated_at": found.updated_at if found else None, "short": short}


def requests(rows: list[e.Request]) -> list[dict[str, Any]]:
    known = names(r.asked_by for r in rows)
    return [_request(r, known) for r in rows]


def _request(r: e.Request, known: dict[UUID, str]) -> dict[str, Any]:
    at = r.step
    return {"id": r.id, "subject_type": r.subject_type, "subject_id": r.subject_id, "title": r.title,
            "amount": _money(r.amount), "currency": r.currency or None, "status": r.status,
            "asked_by": _who(r.asked_by, known), "note": r.note, "step": r.current + 1 if at else None,
            "step_title": at.title if at else None, "steps_total": len(r.steps), "created_at": r.created_at,
            "step_since": r.step_since, "finished_at": r.finished_at}


def full(r: e.Request, decided: list[e.Decision], can: list[str], short: list[int]) -> dict[str, Any]:
    known = names([r.asked_by, *(d.person_id for d in decided), *(p for s in r.steps for p in s.people)])
    steps = []
    for n, s in enumerate(r.steps):
        answers = [{"person": _who(d.person_id, known), "answer": d.answer, "note": d.note, "at": d.created_at}
                   for d in decided if d.step == n]
        steps.append({**_step(s, known), "number": n + 1, "decisions": answers})
    return {**_request(r, known), "steps": steps, "can": can, "short": short}
