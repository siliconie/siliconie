"""Personal data. A person can export their health records and who looked at them. Erasing unlinks their account
from the records but keeps the records: a health place must keep its patients' records, as with payslips."""
from __future__ import annotations

from dataclasses import asdict
from typing import Any
from uuid import UUID

from .ports import store


def export(ctx: Any, person: UUID) -> list[dict[str, Any]]:
    out = []
    for p in store().patients.of_person(person):
        if p.container_id != ctx.container.id:
            continue
        out.append({**asdict(p), "accessed": [{"by": a.by, "what": a.what, "at": a.at, "note": a.note}
                                              for a in store().accesses.of(p.id)]})
    return out


def erase(ctx: Any, person: UUID) -> int:
    n = 0
    for p in store().patients.of_person(person):
        if p.container_id == ctx.container.id:
            p.person_id = None
            store().patients.save(p)
            n += 1
    return n
