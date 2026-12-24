"""A person's data in admissions: the applications they sent, and those about them."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store

FIELDS = ("name", "email", "phone", "previous_school", "guardian_name", "guardian_relation", "guardian_phone",
          "guardian_email", "statement")


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    s = store()
    seen = {a.id: a for a in [*s.applications.sent_by(person), *s.applications.about(person)]}
    return {"applications": [{"place": str(a.container_id), "number": a.number, "status": a.status,
                              "submitted_at": str(a.submitted_at), **{f: getattr(a, f) for f in FIELDS},
                              "date_of_birth": str(a.date_of_birth or "")} for a in seen.values()]}


def erase(ctx: Context, person: UUID) -> int:
    """Applications not taken up lose what they said; an admitted one stays, as the place's record of admission."""
    n = 0
    for a in {x.id: x for x in [*store().applications.sent_by(person), *store().applications.about(
            person)]}.values():
        if a.status == "admitted":
            continue
        for f in FIELDS:
            setattr(a, f, "")
        a.name, a.date_of_birth = "(erased)", None
        store().applications.save(a)
        n += 1
    return n
