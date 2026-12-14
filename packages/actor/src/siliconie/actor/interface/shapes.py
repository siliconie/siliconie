"""How actors are shown."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from ..application import actors
from ..application.ports import store
from ..domain.entities import Actor


def many(found: list[Actor], *, staff: bool = False) -> list[dict[str, Any]]:
    """Actors as anyone who may see them sees them, with each kind's own part under ``details``. Staff also see
    the status and when each was made."""
    handles = store().handles.of_many([a.id for a in found])
    details = actors.describe(found)
    return [one(a, handles.get(a.id), details.get(a.id, {}), staff=staff) for a in found]


def one(a: Actor, handle: str | None, details: dict[str, Any], *, staff: bool = False) -> dict[str, Any]:
    out: dict[str, Any] = {"id": a.id, "kind": a.kind, "display_name": a.display_name, "handle": handle,
                           "avatar": a.avatar_file_id, "active": a.active, "details": details}
    if staff:
        out.update({"status": a.status, "created_at": a.created_at})
    return out


def by_id(actor_id: UUID, *, staff: bool = False) -> dict[str, Any]:
    return many([actors.find(actor_id)], staff=staff)[0]
