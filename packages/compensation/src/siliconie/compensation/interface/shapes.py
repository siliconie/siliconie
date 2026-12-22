"""How compensation is shown in answers."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from siliconie.identity.interface import api as identity

from ..application import pay
from ..application.ports import last_rating, pay_range, store
from ..domain import entities as e


def names(people: Iterable[UUID | None]) -> dict[UUID, str]:
    ids = list(dict.fromkeys(p for p in people if p is not None))
    return {k: a.display_name for k, a in identity.actors(ids).items()} if ids else {}


def line(x: e.Line) -> dict[str, Any]:
    return {"id": x.id, "kind": x.kind, "name": x.name, "amount": x.amount, "currency": x.currency,
            "frequency": x.frequency, "start_on": x.start_on, "end_on": x.end_on, "change": x.change_id}


def changes(found: list[e.Change]) -> list[dict[str, Any]]:
    who = names([*(x.person_id for x in found), *(x.proposed_by for x in found), *(x.decided_by for x in found)])
    return [{"id": x.id, "person": x.person_id, "name": who.get(x.person_id, ""), "kind": x.kind,
             "reason": x.reason, "note": x.note, "line_name": x.name, "amount": x.amount, "currency": x.currency,
             "frequency": x.frequency, "start_on": x.start_on, "end_on": x.end_on, "ends_line": x.ends_line_id,
             "status": x.status, "outside_range": x.outside_range, "proposed_by": x.proposed_by,
             "proposed_by_name": who.get(x.proposed_by, ""), "decided_by": x.decided_by,
             "decided_by_name": who.get(x.decided_by, ""), "decision_note": x.decision_note,
             "created_at": x.created_at, "decided_at": x.decided_at} for x in found]


def plan(p: e.Plan) -> dict[str, Any]:
    return {"id": p.id, "name": p.name, "type": p.type, "description": p.description, "provider": p.provider,
            "cost": p.cost, "currency": p.currency, "employer_share": p.employer_share, "dependants": p.dependants,
            "self_enrol": p.self_enrol, "status": p.status,
            "members": len(store().benefits.of(p.container_id, plan=p.id, status=e.ACTIVE))}


def benefits(found: list[e.Benefit]) -> list[dict[str, Any]]:
    who = names(b.person_id for b in found)
    named = {p.id: p for p in store().plans.many({b.plan_id for b in found})}
    return [{"id": b.id, "plan": b.plan_id, "plan_name": named[b.plan_id].name if b.plan_id in named else "",
             "type": named[b.plan_id].type if b.plan_id in named else "", "person": b.person_id,
             "name": who.get(b.person_id, ""), "start_on": b.start_on, "end_on": b.end_on, "status": b.status,
             "dependants": b.dependants} for b in found]


def person(place: UUID, who: UUID, *, history: bool) -> dict[str, Any]:
    now_paid = pay.on(place, who)
    out = {"person": who, "name": names([who]).get(who, ""), "lines": [line(x) for x in now_paid],
           "monthly": {k: str(v) for k, v in pay.totals(now_paid).items()},
           "benefits": benefits(store().benefits.of(place, person=who, status=e.ACTIVE))}
    if history:
        out.update({"history": [line(x) for x in store().lines.of(place, who)], "pay_range": pay_range(place, who),
                    "last_rating": last_rating(place, who)})
    return out
