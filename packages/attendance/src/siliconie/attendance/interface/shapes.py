"""How attendance is shown in answers."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from siliconie.identity.interface import api as identity

from ..domain import entities as e
from ..domain import rules


def names(people: Iterable[UUID | None]) -> dict[UUID, str]:
    ids = list(dict.fromkeys(p for p in people if p is not None))
    return {k: a.display_name for k, a in identity.actors(ids).items()} if ids else {}


def days(found: list[e.Day], *, private: bool = True) -> list[dict[str, Any]]:
    who = names(d.person_id for d in found)
    out = []
    for d in found:
        shown = {"id": d.id, "person": d.person_id, "name": who.get(d.person_id, ""), "day": d.day,
                 "check_in_at": d.check_in_at, "check_out_at": d.check_out_at, "status": d.status,
                 "late_minutes": d.late_minutes}
        if private:
            shown.update({"break_minutes": d.break_minutes, "minutes": rules.worked(d), "source": d.source,
                          "where_in": d.where_in, "where_out": d.where_out, "note": d.note,
                          "on_a_sheet": d.sheet_id is not None})
        out.append(shown)
    return out


def overtimes(found: list[e.Overtime]) -> list[dict[str, Any]]:
    who = names([*(o.person_id for o in found), *(o.approver_id for o in found), *(o.decided_by for o in found)])
    return [{"id": o.id, "person": o.person_id, "name": who.get(o.person_id, ""), "day": o.day, "minutes": o.minutes,
             "reason": o.reason, "status": o.status, "approver": o.approver_id,
             "approver_name": who.get(o.approver_id, ""), "decided_by_name": who.get(o.decided_by, ""),
             "decided_at": o.decided_at, "decision_note": o.decision_note, "created_at": o.created_at}
            for o in found]


def sheets(found: list[e.Sheet]) -> list[dict[str, Any]]:
    who = names([*(s.person_id for s in found), *(s.approver_id for s in found), *(s.decided_by for s in found)])
    return [{"id": s.id, "person": s.person_id, "name": who.get(s.person_id, ""), "start_on": s.start_on,
             "end_on": s.end_on, "status": s.status, "minutes": s.minutes, "overtime_minutes": s.overtime_minutes,
             "days_worked": s.days_worked, "days_late": s.days_late, "days_absent": s.days_absent,
             "days_off": s.days_off, "approver": s.approver_id, "approver_name": who.get(s.approver_id, ""),
             "submitted_at": s.submitted_at, "decided_by_name": who.get(s.decided_by, ""),
             "decided_at": s.decided_at, "decision_note": s.decision_note, "created_at": s.created_at}
            for s in found]
