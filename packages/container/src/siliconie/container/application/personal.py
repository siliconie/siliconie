"""A person's data in container: their memberships and their requests to join."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from .ports import now, store

LIMIT = 10000


def export_person(ctx: Any, person_id: UUID) -> dict[str, Any] | None:
    s = store()
    found = s.memberships.of_member(person_id, None, LIMIT)
    if not found:
        return None
    return {"memberships": [{"container": m.container_id, "status": m.status, "origin": m.origin,
                             "joined_at": m.joined_at, "ended_at": m.ended_at} for m in found]}


def erase_person(ctx: Any, person_id: UUID) -> int:
    at = now()
    return store().memberships.end_all(person_id, at) + store().requests.withdraw_all(person_id, at)
