"""A person's data in attendance: their days, overtime and timesheets, everywhere."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    s = store()
    return {"days": [{"place": str(d.container_id), "day": str(d.day), "check_in_at": str(d.check_in_at or ""),
                      "check_out_at": str(d.check_out_at or ""), "status": d.status, "where_in": d.where_in,
                      "where_out": d.where_out, "note": d.note} for d in s.days.everywhere(person)],
            "overtime": [{"place": str(o.container_id), "day": str(o.day), "minutes": o.minutes, "reason": o.reason,
                          "status": o.status} for o in s.overtimes.everywhere(person)],
            "sheets": [{"place": str(x.container_id), "start_on": str(x.start_on), "end_on": str(x.end_on),
                        "status": x.status, "minutes": x.minutes} for x in s.sheets.everywhere(person)]}


def erase(ctx: Context, person: UUID) -> int:
    """Where they were and what they wrote go; the hours stay, as employers must keep them."""
    s = store()
    found = s.days.everywhere(person)
    for d in found:
        d.where_in = d.where_out = d.note = ""
        s.days.save(d)
    for o in s.overtimes.everywhere(person):
        o.reason = ""
        s.overtimes.save(o)
    return len(found)
