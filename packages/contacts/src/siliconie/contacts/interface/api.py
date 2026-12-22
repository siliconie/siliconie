"""For other packages: name contacts, find one by address, or keep a new one.

    from siliconie.contacts.interface import api as contacts

    found = contacts.ensure(ctx, name="Asha Juma", email="asha@example.com")   # in the place in ctx
    contacts.summaries([found["id"]])

A contact merged into another still answers, with ``merged_into``: listen to ``contacts.contact.merged`` to move
what you keep onto the one to use."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from ..application import contacts
from ..application.ports import refusals, store
from ..domain import entities as e
from ..domain import rules
from . import shapes

PERSON, ORGANISATION = e.PERSON, e.ORGANISATION


def summaries(ids: Iterable[Any]) -> dict[UUID, dict[str, Any]]:
    """Id, kind, name, title and whether archived, of each contact found; any place's."""
    wanted = {i if isinstance(i, UUID) else UUID(str(i)) for i in ids if i}
    return {c.id: {**shapes.short(c), "container": c.container_id, "merged_into": c.merged_into_id}
            for c in store().contacts.many(wanted)}


def in_place(contact_id: Any, place: UUID) -> bool:
    """Whether the contact is one the place keeps, and still in use."""
    try:
        c = store().contacts.get(contact_id if isinstance(contact_id, UUID) else UUID(str(contact_id)))
    except ValueError:
        return False
    return c is not None and c.container_id == place and c.merged_into_id is None


def ensure(ctx: Context, *, name: str, email: str = "", phone: str = "", kind: str = PERSON,
           person: UUID | None = None, tags: Iterable[str] = ()) -> dict[str, Any]:
    """The contact in the place in ``ctx`` with this email address, phone number or account; kept now if there is
    none. A merged one answers as the one it was merged into."""
    with refusals():
        emails = rules.emails([email]) if email else []
        phones = rules.phones([phone], contacts.calling_code(ctx)) if phone else []
        found = store().contacts.matching(ctx.container.id, emails=emails, phones=phones, person=person)
        if found:
            return shapes.short(contacts.current(found[0]))
        made = contacts.create(ctx, kind, {"name": name, "emails": emails, "phones": phones, "person": person,
                                           "tags": list(tags)})
    return shapes.short(made)
