"""A person's data in contracts: those they work under as themself."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from ..domain import entities as e
from . import documents
from .ports import store


def _contracts(person: UUID) -> list[e.Contract]:
    return store().contracts.of_contractor(None, person, None, 100000)


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    return {"contracts": [{
        "title": c.title, "reference": c.reference, "status": c.status, "sum": str(c.sum), "currency": c.currency,
        "certificates": [{"number": x.number, "status": x.status, "payable": str(x.payable), "paid": str(x.paid),
                          "note": x.note, "documents": [str(d) for d in x.documents]}
                         for x in store().certificates.of(c.id) if x.by_contractor or x.status == e.CERTIFIED]}
        for c in _contracts(person)]}


def erase(ctx: Context, person: UUID) -> int:
    """Contracts and what was paid are the other side's accounts too: they stay, under an id that no longer has a
    name. The person's own words and documents go."""
    found = _contracts(person)
    for c in found:
        for x in store().certificates.of(c.id):
            if x.note or x.documents:
                documents.drop(documents.home(None), x.documents)
                x.note, x.documents = "", []
                store().certificates.save(x)
    return len(found)
