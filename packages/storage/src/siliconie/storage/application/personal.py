"""What storage holds about a person: the files they uploaded."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, on

from ..domain.entities import DELETED
from . import files
from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any] | None:
    found = [f for f in store().files.of_person(person) if f.status != DELETED]
    if not found:
        return None
    return {"files": [{"id": f.id, "name": f.name, "content_type": f.content_type, "size": f.size,
                       "purpose": f.purpose, "place": f.container_id, "created_at": f.created_at} for f in found]}


def erase(ctx: Context, person: UUID) -> int:
    """Delete the files a person uploaded for themselves; files kept for a place's records (with a purpose)
    stay, no longer saying who uploaded them."""
    s, gone = store(), 0
    for f in s.files.of_person(person):
        if not f.purpose and f.status != DELETED:
            files.delete(ctx, f)
            gone += 1
    return gone + s.files.forget_person(person)


@on("identity.account.closed")
def account_closed(ctx: Context, event: Any) -> None:
    erase(ctx, event.person)


LISTENERS = [account_closed]
