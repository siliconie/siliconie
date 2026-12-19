"""A person's data in credentials: every record about them, whoever keeps it, and the checks they made."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from . import records
from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    return {
        "credentials": [{"place": None if r.own else str(r.container_id), "title": r.title, "issuer": r.issuer,
                         "number": r.number, "starts_on": str(r.starts_on or ""), "expires_on": str(r.expires_on or ""),
                         "status": r.status, "reason": r.reason, "note": r.note, "file": str(r.file_id or ""),
                         "shared_with": [str(s.container_id) for s in store().shares.of(r.id)]}
                        for r in store().records.about(person)],
        "checks_made": [{"credential": str(c.record_id), "passed": c.passed, "note": c.note, "at": str(c.at)}
                        for c in store().checks.by(person)],
    }


def erase(ctx: Context, person: UUID) -> int:
    """Records about them go, with their files. Checks they made of others' stay, under an id without a name."""
    found = store().records.about(person)
    for r in found:
        records.delete(r)
    return len(found)
