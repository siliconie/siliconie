"""What identity holds about a person, for the kernel's personal-data requests. Identity's data is platform-wide,
so the request's container does not narrow it."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from .models import Credential, Person


def export_person(ctx: Any, person_id: UUID) -> dict[str, Any] | None:
    person = Person.objects.filter(id=person_id).first()
    if person is None:
        return None
    return {
        "id": person.id, "status": person.status, "display_name": person.display_name, "locale": person.locale,
        "time_zone": person.time_zone, "created_at": person.created_at,
        "identifiers": [{"kind": i.kind, "value": i.value, "verified_at": i.verified_at}
                        for i in person.identifiers.order_by("created_at")],
        "methods": sorted(Credential.objects.filter(person=person).values_list("method", flat=True)),
        "sessions": [{"created_at": s.created_at, "last_seen_at": s.last_seen_at, "ended_at": s.ended_at,
                      "audience": s.audience} for s in person.sessions.order_by("created_at")],
    }


def erase_person(ctx: Any, person_id: UUID) -> int:
    from .account import close

    person = Person.objects.filter(id=person_id).first()
    if person is None:
        return 0
    close(person)
    person.sessions.all().delete()
    return 1
