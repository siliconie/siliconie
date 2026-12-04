"""What identity holds about a person, for the kernel's personal-data requests. Identity's data is platform-wide,
so the request's container does not narrow it."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from .account import close
from .ports import store


def export_person(ctx: Any, person_id: UUID) -> dict[str, Any] | None:
    s = store()
    person = s.people.get(person_id)
    if person is None:
        return None
    return {
        "id": person.id, "status": person.status, "display_name": person.display_name, "locale": person.locale,
        "time_zone": person.time_zone, "created_at": person.created_at, "handle": s.handles.of("person", person.id),
        "avatar_file_id": person.avatar_file_id,
        "identifiers": [{"kind": i.kind, "value": i.value, "verified_at": i.verified_at}
                        for i in s.identifiers.of(person.id)],
        "methods": s.credentials.methods(person.id, unconfirmed=True),
        "links": [{"provider": k.provider, "issuer": k.issuer, "created_at": k.created_at,
                   "last_used_at": k.last_used_at} for k in s.links.of(person.id)],
        "sessions": [{"created_at": x.created_at, "last_seen_at": x.last_seen_at, "ended_at": x.ended_at,
                      "audience": x.audience} for x in s.sessions.of(person.id)],
    }


def erase_person(ctx: Any, person_id: UUID) -> int:
    s = store()
    person = s.people.get(person_id)
    if person is None:
        return 0
    close(person)
    s.sessions.remove_all(person.id)
    return 1
