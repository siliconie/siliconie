"""How ballots are shown in answers."""
from __future__ import annotations

from typing import Any

from ..application import ballots
from ..application.ports import store
from ..domain import entities as e


def ballot(b: e.Ballot, *, staff: bool = False, person: Any = None) -> dict[str, Any]:
    options = store().options.of(b.id)
    out: dict[str, Any] = {
        "id": b.id, "title": b.title, "description": b.description, "kind": b.kind, "choice": b.choice,
        "most": b.most, "seats": b.seats, "secret": b.secret, "live": b.live, "voters": b.voters, "quorum": b.quorum,
        "opens_at": b.opens_at, "closes_at": b.closes_at, "status": b.status, "eligible": b.eligible,
        "reason": b.reason, "created_at": b.created_at, "opened_at": b.opened_at, "closed_at": b.closed_at,
        "options": [{"id": o.id, "label": o.label, "person": o.person_id} for o in options],
    }
    if b.status == e.CLOSED:
        out["result"] = b.result
    elif b.status == e.OPEN and (staff or b.live):
        out["result"] = ballots.counts_now(b)
    if b.status in (e.OPEN, e.CLOSED):
        out["cast"] = store().electors.counts(b.id)[1]
    if staff:
        out["people"] = store().electors.listed(b.id) if b.voters == e.LISTED else []
    if person is not None:
        me = store().electors.of(b.id, person)
        out["may_vote"] = ballots.may_vote(b, person)
        out["voted_at"] = me.voted_at if me else None
        out["my_choices"] = [] if b.secret else store().choices.mine(b.id, person)
    return out
