"""A person's data in contacts: the contacts linked to their account, in the places that keep them."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import now, store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    return {"contacts": [{"place": str(c.container_id), "name": c.name, "title": c.title, "emails": c.emails,
                          "phones": c.phones, "address": c.address, "tags": c.tags, "note": c.note}
                         for c in store().contacts.of_person(person)]}


def erase(ctx: Context, person: UUID) -> int:
    """Each place keeps its own contact, which is the place's record of dealing with them, but no longer linked to
    the account."""
    found = store().contacts.of_person(person)
    for c in found:
        c.person_id, c.updated_at = None, now()
        store().contacts.save(c)
    return len(found)
