"""A person's data in analytics: their consent and the events kept under their key or their browsers."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from . import people
from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    s = store()
    links = s.links.of_person(person)
    keys = list({people.key_of(person), *[x.key for x in links]})
    found = s.events.of_keys(keys, 5000) + s.events.of_visitors([x.visitor for x in links], 5000)
    seen, events = set(), []
    for x in sorted(found, key=lambda x: x.at):
        if x.id in seen:
            continue
        seen.add(x.id)
        events.append({"at": x.at.isoformat(), "kind": x.kind, "route": x.route, "component": x.component,
                       "subject": f"{x.subject_type}:{x.subject_id}" if x.subject_type else None,
                       "query": x.query or None, "place": str(x.container_id) if x.container_id else None})
    consent = s.consents.get(person)
    return {"consent": consent.level if consent else None, "browsers": len(links), "events": events}


def erase(ctx: Context, person: UUID) -> int:
    s = store()
    gone = people.forget(person) + len(s.links.of_person(person)) + (s.consents.get(person) is not None)
    s.links.delete_person(person)
    s.consents.delete(person)
    return gone
