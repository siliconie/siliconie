"""What actor holds about a person, for the kernel's personal-data requests. Actors are platform-wide, so the
request's container does not narrow it."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from . import actors
from .kinds import hook
from .ports import store


def export(ctx: Any, actor_id: UUID) -> dict[str, Any] | None:
    s = store()
    actor = s.actors.get(actor_id)
    if actor is None:
        return None
    return {"id": actor.id, "kind": actor.kind, "status": actor.status, "display_name": actor.display_name,
            "handle": s.handles.of(actor.id), "avatar_file_id": actor.avatar_file_id,
            "created_at": actor.created_at, **hook(actor.kind).personal_data(ctx, actor.id)}


def erase(ctx: Any, actor_id: UUID) -> int:
    return actors.erase(ctx, actor_id)
