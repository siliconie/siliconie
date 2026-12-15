"""A person's data in roster: where they are on a crew, and their shifts. Erasing keeps the crew record (shifts and
other packages' work point at it) without their name or phone, and takes them off the active crew."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import now, store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    s = store()
    crews = s.crews.of_person(person)
    start = datetime(2000, 1, 1, tzinfo=timezone.utc)
    shifts = s.shifts.of_crew([c.id for c in crews], start, now().replace(year=now().year + 10)) if crews else []
    return {"crews": [{"place": str(c.container_id), "name": c.name, "phone": c.phone, "skills": c.skills,
                       "active": c.active} for c in crews],
            "shifts": [{"starts_at": x.starts_at.isoformat(), "ends_at": x.ends_at.isoformat(), "note": x.note}
                       for x in shifts]}


def erase(ctx: Context, person: UUID) -> int:
    s = store()
    count = 0
    for c in s.crews.of_person(person):
        c.name, c.phone, c.active = "Former crew member", "", False
        s.crews.save(c)
        count += 1
    return count
