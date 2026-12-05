"""A person's data in authority: the roles they hold and the records they own or work on."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from . import assignments, ownership
from .ports import store


def export_assignments(ctx: Any, person_id: UUID) -> dict[str, Any] | None:
    found = store().assignments.of_person(person_id)
    if not found:
        return None
    roles = store().roles.many({a.role_id for a in found})
    return {"assignments": [{"container": a.container_id, "role": roles[a.role_id].code if a.role_id in roles else "",
                             "status": a.status, "origin": a.origin, "effective_from": a.effective_from,
                             "effective_until": a.effective_until, "created_at": a.created_at} for a in found]}


def erase_assignments(ctx: Any, person_id: UUID) -> int:
    before = len([a for a in store().assignments.of_person(person_id) if a.status in ("active", "suspended")])
    assignments.end_all(person_id)
    return before


def export_ownership(ctx: Any, person_id: UUID) -> dict[str, Any] | None:
    found = store().relationships.involving(person_id, None)
    if not found:
        return None
    given: dict = {}
    for x in store().links.of_person(person_id, None):
        given.setdefault(x.record_id, set()).add(x.relation)
    return {"records": [{"resource": r.resource, "id": r.resource_id, "container": r.container_id,
                         "relation": sorted(r.relations_of(person_id) | given.get(r.id, set()))} for r in found]}


def erase_ownership(ctx: Any, person_id: UUID) -> int:
    found = store().relationships.involving(person_id, None)
    ownership.account_closed(person_id)
    return len(found)
