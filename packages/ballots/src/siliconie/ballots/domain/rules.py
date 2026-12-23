"""Rules about ballots, free of storage: what a ballot may be set to, and how a count becomes a result."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from . import entities as e
from .errors import Refused, Rejected


def text(value: Any, field: str, most: int, *, needed: bool = False) -> str:
    out = str(value or "").strip()
    if needed and not out:
        raise Rejected(field, "required")
    if len(out) > most:
        raise Rejected(field, "too_long")
    return out


def check(b: e.Ballot, options: list[e.Option]) -> None:
    """A ballot ready to open: its settings agree with each other and with its options."""
    if b.kind not in e.KINDS:
        raise Rejected("kind", "invalid_ballot_kind")
    if b.choice not in (e.ONE, e.MANY):
        raise Rejected("choice", "invalid_ballot_choice")
    if b.voters not in (e.MEMBERS, e.LISTED):
        raise Rejected("voters", "invalid_ballot_voters")
    if not 0 <= b.quorum <= 100:
        raise Rejected("quorum", "invalid_quorum")
    if len(options) < 2:
        raise Rejected("options", "two_options_at_least")
    if len(options) > e.MOST_OPTIONS:
        raise Rejected("options", "too_many_options")
    labels = [o.label.casefold() for o in options]
    if len(set(labels)) != len(labels):
        raise Rejected("options", "options_repeat")
    if not 1 <= b.seats < len(options):
        raise Rejected("seats", "invalid_winners")
    if b.choice == e.ONE:
        b.most = 1
    elif not 1 <= b.most <= len(options):
        raise Rejected("most", "invalid_most")
    if b.kind == e.ELECTION and any(o.person_id is None for o in options):
        raise Rejected("options", "candidates_are_people")
    if b.opens_at and b.closes_at and b.closes_at <= b.opens_at:
        raise Rejected("closes_at", "closes_before_it_opens")


def picks(b: e.Ballot, options: list[e.Option], chosen: list[Any]) -> list[UUID]:
    """The options a voter picked, checked against the ballot."""
    have = {str(o.id): o.id for o in options}
    out: list[UUID] = []
    for c in chosen or []:
        found = have.get(str(c))
        if found is None:
            raise Rejected("options", "no_such_option")
        if found not in out:
            out.append(found)
    if not out:
        raise Rejected("options", "choose_an_option")
    if len(out) > b.most:
        raise Rejected("options", "too_many_chosen")
    return out


def result(b: e.Ballot, options: list[e.Option], counts: dict[UUID, int], cast: int) -> dict[str, Any]:
    """Who voted, how each option did, and which won: the ``seats`` options with most votes, unless too few voted
    (the quorum) or the last seat is tied."""
    turnout = round(100 * cast / b.eligible, 1) if b.eligible else 0.0
    quorum_met = b.quorum == 0 or (b.eligible > 0 and 100 * cast >= b.quorum * b.eligible)
    papers = sum(counts.values())
    rows = sorted(({"option": str(o.id), "label": o.label, "person": str(o.person_id) if o.person_id else None,
                    "votes": counts.get(o.id, 0),
                    "percent": round(100 * counts.get(o.id, 0) / papers, 1) if papers else 0.0} for o in options),
                  key=lambda r: (-r["votes"], options_order(options, r["option"])))
    winners: list[str] = []
    tie = False
    if quorum_met and cast > 0:
        cut = rows[b.seats - 1]["votes"]
        tie = cut > 0 and len(rows) > b.seats and rows[b.seats]["votes"] == cut
        winners = [r["option"] for r in rows[:b.seats] if r["votes"] > 0 and not (tie and r["votes"] == cut)]
    return {"cast": cast, "eligible": b.eligible, "turnout": turnout, "quorum": b.quorum, "quorum_met": quorum_met,
            "counts": rows, "winners": winners, "tie": tie}


def options_order(options: list[e.Option], option: str) -> int:
    for o in options:
        if str(o.id) == option:
            return o.position
    return 0


def editable(b: e.Ballot) -> None:
    if b.status != e.DRAFT:
        raise Refused("ballot_not_draft")
