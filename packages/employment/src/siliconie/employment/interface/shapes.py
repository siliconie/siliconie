"""How staff records are shown in answers."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from siliconie.identity.interface import api as identity
from siliconie.positions.interface import api as positions

from ..application.ports import store, today
from ..domain import entities as e
from ..domain import rules


def names(people: Iterable[UUID | None]) -> dict[UUID, str]:
    ids = list(dict.fromkeys(p for p in people if p is not None))
    return {k: a.display_name for k, a in identity.actors(ids).items()} if ids else {}


def _titles(ids: Iterable[UUID]) -> dict[UUID, str]:
    out = {}
    for p in set(ids):
        found = positions.position(p)
        out[p] = found["title"] if found else ""
    return out


def employments(found: list[e.Employment]) -> list[dict[str, Any]]:
    titles = _titles(m.position_id for m in found)
    who = names(m.manager_id for m in found)
    return [{"id": m.id, "employee": m.employee_id, "position": m.position_id,
             "position_title": titles.get(m.position_id, ""), "manager": m.manager_id,
             "manager_name": who.get(m.manager_id, ""), "type": m.type, "arrangement": m.arrangement,
             "start_on": m.start_on, "end_on": m.end_on, "end_reason": m.end_reason, "status": m.status,
             "roles_given": [g["role"] for g in m.granted]} for m in found]


def employees(found: list[e.Employee], *, private: bool = False) -> list[dict[str, Any]]:
    who = names(x.person_id for x in found)
    now_in: dict[UUID, list[e.Employment]] = {}
    for x in found:
        now_in[x.id] = store().employments.current(x.id)
    titles = _titles(m.position_id for ms in now_in.values() for m in ms)
    out = []
    for x in found:
        shown = {"id": x.id, "person": x.person_id, "name": who.get(x.person_id, ""), "number": x.number,
                 "status": x.status, "work_email": x.work_email, "work_phone": x.work_phone,
                 "positions": [{"employment": m.id, "position": m.position_id,
                                "title": titles.get(m.position_id, ""), "status": m.status}
                               for m in now_in[x.id]],
                 "created_at": x.created_at}
        if private:
            shown.update({"birth_day": x.birth_day, "national_id": x.national_id,
                          "emergency_name": x.emergency_name, "emergency_phone": x.emergency_phone, "note": x.note})
        out.append(shown)
    return out


def contracts(found: list[e.Contract]) -> list[dict[str, Any]]:
    return [{"id": c.id, "employment": c.employment_id, "kind": c.kind, "title": c.title, "terms": c.terms,
             "start_on": c.start_on, "end_on": c.end_on, "signed_on": c.signed_on, "status": c.status}
            for c in found]


def events(found: list[e.Event]) -> list[dict[str, Any]]:
    who = names(v.by for v in found)
    return [{"employment": v.employment_id, "kind": v.kind, "on": v.on, "before": v.before, "after": v.after,
             "note": v.note, "by": v.by, "by_name": who.get(v.by, ""), "at": v.at} for v in found]


def warnings(found: list[e.Warning]) -> list[dict[str, Any]]:
    who = names(w.by for w in found)
    at = today()
    return [{"id": w.id, "level": w.level, "reason": w.reason, "issued_on": w.issued_on, "expires_on": w.expires_on,
             "by": w.by, "by_name": who.get(w.by, ""), "acknowledged_at": w.acknowledged_at,
             "withdrawn": w.withdrawn, "live": rules.warning_live(w, at)} for w in found]


def record(x: e.Employee, *, private: bool) -> dict[str, Any]:
    """A staff record in full: details, employments with their history and contracts, and (private) warnings."""
    ms = store().employments.of(x.id)
    ids = [m.id for m in ms]
    out = {**employees([x], private=private)[0], "employments": employments(ms),
           "contracts": contracts(store().contracts.of(ids)), "history": events(store().events.of(ids))}
    if private:
        out["warnings"] = warnings(store().warnings.of(x.id))
    return out
