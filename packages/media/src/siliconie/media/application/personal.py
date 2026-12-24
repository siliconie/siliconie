"""A person's data in media: what they uploaded to a place's library. The assets are the place's; erasing someone
only stops them being named as the uploader."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    return {"uploads": [{"place": str(a.container_id), "name": a.name, "kind": a.kind,
                         "created_at": str(a.created_at or "")} for a in store().assets.everywhere(person)]}


def erase(ctx: Context, person: UUID) -> int:
    found = store().assets.everywhere(person)
    for a in found:
        a.uploaded_by = None
        store().assets.save(a)
    return len(found)
