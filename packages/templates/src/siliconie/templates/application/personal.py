"""A person's data in templates: the templates they started. They belong to the place; erasing someone stops them
being named as the author."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    return {"templates": [{"place": str(t.container_id), "name": t.name, "kind": t.kind, "status": t.status}
                          for t in store().templates.everywhere(person)]}


def erase(ctx: Context, person: UUID) -> int:
    found = store().templates.everywhere(person)
    for t in found:
        t.created_by = None
        store().templates.save(t)
    return len(found)
