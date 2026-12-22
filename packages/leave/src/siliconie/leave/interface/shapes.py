"""How leave is shown in answers."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from siliconie.identity.interface import api as identity

from ..application import book
from ..application.ports import store
from ..domain import entities as e


def names(people: Iterable[UUID | None]) -> dict[UUID, str]:
    ids = list(dict.fromkeys(p for p in people if p is not None))
    return {k: a.display_name for k, a in identity.actors(ids).items()} if ids else {}


def kind(k: e.Kind) -> dict[str, Any]:
    return {"id": k.id, "name": k.name, "paid": k.paid, "days_a_year": k.days_a_year, "carry_most": k.carry_most,
            "notice_days": k.notice_days, "may_go_below": k.may_go_below, "half_days": k.half_days,
            "archived": k.archived}


def requests(found: list[e.Request], *, private: bool = True) -> list[dict[str, Any]]:
    kinds = {k.id: k for k in store().kinds.many({r.kind_id for r in found})}
    who = names([*(r.person_id for r in found), *(r.approver_id for r in found), *(r.decided_by for r in found)])
    out = []
    for r in found:
        shown = {"id": r.id, "person": r.person_id, "name": who.get(r.person_id, ""), "start_on": r.start_on,
                 "end_on": r.end_on, "start_half": r.start_half, "end_half": r.end_half, "status": r.status}
        if private:
            k = kinds.get(r.kind_id)
            shown.update({"kind": r.kind_id, "kind_name": k.name if k else "", "days": r.days, "reason": r.reason,
                          "via": r.via, "approver": r.approver_id, "approver_name": who.get(r.approver_id, ""),
                          "decided_by_name": who.get(r.decided_by, ""), "decided_at": r.decided_at,
                          "decision_note": r.decision_note, "created_at": r.created_at})
        out.append(shown)
    return out


def balances(place: UUID, person: UUID, year: int) -> list[dict[str, Any]]:
    out = []
    for k in store().kinds.of(place):
        s = book.standing(place, person, k, year)
        b = s["balance"]
        out.append({"kind": k.id, "kind_name": k.name, "year": year, "allowance": b.allowance, "carried": b.carried,
                    "adjustment": b.adjustment, "taken": s["taken"], "waiting": s["waiting"],
                    "available": s["available"], "note": b.note})
    return out


def holiday(h: e.Holiday) -> dict[str, Any]:
    return {"id": h.id, "day": h.day, "name": h.name}
