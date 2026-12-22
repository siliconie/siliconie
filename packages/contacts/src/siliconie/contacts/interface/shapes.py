"""How contacts are shown in answers."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from siliconie.identity.interface import api as identity

from ..domain import entities as e


def names(people: Iterable[UUID | None]) -> dict[UUID, str]:
    ids = list(dict.fromkeys(p for p in people if p is not None))
    return {k: a.display_name for k, a in identity.actors(ids).items()} if ids else {}


def contact(c: e.Contact, *, organisation: str = "", owner: str = "") -> dict[str, Any]:
    return {"id": c.id, "kind": c.kind, "name": c.name, "title": c.title, "organisation": c.organisation_id,
            "organisation_name": organisation, "emails": c.emails, "phones": c.phones, "address": c.address,
            "website": c.website, "tags": c.tags, "owner": c.owner_id, "owner_name": owner, "person": c.person_id,
            "note": c.note, "archived": c.archived, "merged_into": c.merged_into_id, "created_at": c.created_at,
            "updated_at": c.updated_at}


def short(c: e.Contact) -> dict[str, Any]:
    return {"id": c.id, "kind": c.kind, "name": c.name, "title": c.title, "archived": c.archived}


def many(found: list[e.Contact]) -> list[dict[str, Any]]:
    """Contacts with the names of their organisations and owners."""
    from ..application.ports import store

    orgs = {o.id: o.name for o in store().contacts.many({c.organisation_id for c in found if c.organisation_id})}
    owners = names(c.owner_id for c in found)
    return [contact(c, organisation=orgs.get(c.organisation_id, ""), owner=owners.get(c.owner_id, ""))
            for c in found]
