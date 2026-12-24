"""How campaigns are shown in answers."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from siliconie.identity.interface import api as identity

from ..application.ports import store
from ..domain import entities as e


def names(people: Iterable[UUID | None]) -> dict[UUID, str]:
    ids = list(dict.fromkeys(p for p in people if p is not None))
    return {k: a.display_name for k, a in identity.actors(ids).items()} if ids else {}


def progress(c: e.Campaign) -> int:
    return min(100, int(100 * c.raised / c.goal)) if c.goal > 0 else 0


def brief(c: e.Campaign) -> dict[str, Any]:
    return {"id": c.id, "title": c.title, "goal": c.goal, "currency": c.currency, "raised": c.raised,
            "givers": c.givers, "progress": progress(c), "ends_at": c.ends_at, "status": c.status,
            "visibility": c.visibility}


def wall(c: e.Campaign, limit: int = 30) -> list[dict[str, Any]]:
    """Received gifts, newest first: a public giver's name and message, and the amount if the campaign shows
    amounts; the rest as 'Anonymous'."""
    found = store().gifts.page(c.id, None, limit, statuses=[e.RECEIVED])
    who = names(g.person_id for g in found if g.public)
    return [{"name": (g.name or who.get(g.person_id, "")) if g.public else "",
             "message": g.message if g.public else "",
             "amount": g.amount if (g.public and c.show_amounts) else None, "at": g.received_at} for g in found]


def campaign(c: e.Campaign, *, staff: bool = False, person: UUID | None = None) -> dict[str, Any]:
    out = {**brief(c), "story": c.story, "minimum": c.minimum, "suggested": c.suggested,
           "show_amounts": c.show_amounts, "reason": c.reason, "launched_at": c.launched_at,
           "closed_at": c.closed_at, "goal_reached_at": c.goal_reached_at,
           "milestones": [{"id": m.id, "title": m.title, "amount": m.amount, "status": m.status, "note": m.note,
                           "spent_at": m.spent_at} for m in store().milestones.of(c.id)],
           "updates": [{"id": u.id, "title": u.title, "body": u.body, "at": u.at}
                       for u in store().updates.of(c.id, 20)],
           "wall": wall(c)}
    if person is not None:
        out["my_gifts"] = gifts(store().gifts.page(c.id, None, 20, person=person))
    return out


def gifts(found: list[e.Gift]) -> list[dict[str, Any]]:
    who = names(g.person_id for g in found)
    return [{"id": g.id, "campaign": g.campaign_id, "amount": g.amount, "currency": g.currency,
             "person": g.person_id, "name": g.name or who.get(g.person_id, ""), "public": g.public,
             "message": g.message, "way": g.way, "reference": g.reference, "status": g.status,
             "created_at": g.created_at, "received_at": g.received_at} for g in found]
