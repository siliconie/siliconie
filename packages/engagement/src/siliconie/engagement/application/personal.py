"""A person's engagement, for the kernel's personal data requests: everything they did can be exported, and
erasing it takes it away and out of every target's counts. Reports others filed stay; mentions of the person go."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from ..domain import entities as e
from ..domain import rules
from .ports import now, store


def export(ctx: Any, person: UUID) -> dict[str, Any]:
    s = store()

    def t(x: Any) -> dict[str, Any]:
        return {"target_type": x.target_type, "target_id": x.target_id, "at": x.created_at}

    return {
        "reactions": [{**t(r), "kind": r.kind, "value": r.value} for r in s.reactions.all_by(person)],
        "ratings": [{**t(r), "value": r.value, "review": r.review, "criteria": r.criteria, "reply": r.reply}
                    for r in s.ratings.all_by(person)],
        "bookmarks": [{**t(b), "collection": b.collection} for b in s.bookmarks.all_by(person)],
        "follows": [t(f) for f in s.follows.all_by(person)],
        "shares": [{**t(x), "note": x.note, "destination_type": x.destination_type,
                    "destination_id": x.destination_id} for x in s.shares.all_by(person)],
        "mentions": [t(m) for m in s.mentions.all_by(person)],
        "reports": [{**t(r), "reason": r.reason, "details": r.details, "status": r.status}
                    for r in s.reports.all_by(person)],
    }


def erase(ctx: Any, person: UUID) -> int:
    s = store()
    counters: dict[e.Target, e.Counter] = {}

    def counter(x: Any) -> e.Counter:
        target = e.Target(x.target_type, x.target_id)
        if target not in counters:
            counters[target] = s.counters.locked(target, x.container_id)
        return counters[target]

    gone = 0
    reactions = s.reactions.all_by(person)
    for r in reactions:
        rules.count(counter(r), "reactions", -1, rules.reaction_key(r.kind, r.value))
    s.reactions.delete([r.id for r in reactions])
    ratings = s.ratings.all_by(person)
    for r in ratings:
        if not r.hidden:
            rules.count(counter(r), "ratings", -1, str(r.value))
    s.ratings.delete([r.id for r in ratings])
    bookmarks = s.bookmarks.all_by(person)
    for b in bookmarks:
        rules.count(counter(b), "bookmarks", -1)
    s.bookmarks.delete([b.id for b in bookmarks])
    follows = s.follows.all_by(person)
    for f in follows:
        rules.count(counter(f), "follows", -1)
    s.follows.delete([f.id for f in follows])
    shares = s.shares.all_by(person)
    for x in shares:
        rules.count(counter(x), "shares", -1)
    s.shares.delete([x.id for x in shares])
    mentions = s.mentions.all_by(person)
    s.mentions.delete([m.id for m in mentions])
    reports = s.reports.all_by(person)
    for r in reports:
        if r.status not in e.CLOSED:
            rules.count(counter(r), "reports_open", -1)
    s.reports.delete([r.id for r in reports])
    for c in counters.values():
        c.updated_at = now()
        s.counters.save(c)
    gone = len(reactions) + len(ratings) + len(bookmarks) + len(follows) + len(shares) + len(mentions) + len(reports)
    return gone
