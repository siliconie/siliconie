"""A person's data in verification: the claims they made about themself."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    return {"claims": [{"kind": c.kind, "title": c.title, "details": c.details, "status": c.status,
                        "submitted_at": str(c.submitted_at or ""), "decided_at": str(c.decided_at or ""),
                        "valid_until": str(c.valid_until or "")} for c in store().claims.of_person(person)]}


def erase(ctx: Context, person: UUID) -> int:
    """What they claimed goes; the record that a claim was made and decided stays, for the platform's audit."""
    found = store().claims.of_person(person)
    for c in found:
        c.details, c.title = {}, "—"
        store().claims.save(c)
    return len(found)
