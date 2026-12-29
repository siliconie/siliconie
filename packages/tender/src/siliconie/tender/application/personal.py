"""A person's data in tender: bids they made as themself, and questions they asked."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from siliconie.boq.interface import api as boq

from ..domain import entities as e
from . import documents
from .ports import store


def _bids(person: UUID) -> list[e.Bid]:
    return store().bids.page(None, person, None, 100000)


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    return {"bids": [{"tender": str(b.tender_id), "status": b.status, "note": b.note, "security": b.security,
                      "security_amount": str(b.security_amount) if b.security_amount is not None else None,
                      "total": boq.offer(b.offer_id)["total"] if b.offer_id else None,
                      "documents": [str(d) for d in b.documents], "submitted_at": str(b.submitted_at or "")}
                     for b in _bids(person)],
            "questions": [{"tender": str(q.tender_id), "text": q.text, "answer": q.answer}
                          for q in store().questions.by(person)]}


def erase(ctx: Context, person: UUID) -> int:
    """Drafts go. A submitted bid is the buyer's record too: it stays, without its words and documents, under an id
    that no longer has a name. Questions stay, without who asked."""
    bids, questions = _bids(person), store().questions.by(person)
    for b in bids:
        documents.drop(documents.home(None), b.documents)
        if b.status in (e.DRAFT, e.MISSED, e.WITHDRAWN):
            if b.offer_id:
                boq.offer_remove(b.offer_id)
            store().bids.remove(b.id)
        else:
            b.note, b.security, b.security_amount, b.documents = "", "", None, []
            store().bids.save(b)
    for q in questions:
        q.person_id = None
        store().questions.save(q)
    return len(bids) + len(questions)
