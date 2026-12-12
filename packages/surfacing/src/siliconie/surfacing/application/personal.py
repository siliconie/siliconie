"""A person's data in surfacing: only the listings they made, by name. Views are counted, never by person; what
people liked, saved and followed is kept by engagement."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    return {"listings_made": [{"id": str(x.id), "title": x.title, "place": str(x.container_id),
                               "created_at": x.created_at.isoformat() if x.created_at else None}
                              for x in store().listings.by_person(person)]}


def erase(ctx: Context, person: UUID) -> int:
    """Take the person's name off the listings they made; the listings stay, as the place's."""
    return store().listings.forget_person(person)
