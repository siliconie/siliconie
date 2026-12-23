"""A person's data in passes: the passes they hold. Erasing them leaves the passes (the place's record of who was let
in) without the name printed on them."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    return {"passes": [{"place": str(p.container_id), "label": p.label, "status": p.status, "uses": p.uses,
                        "issued_at": str(p.issued_at or ""), "last_used_at": str(p.last_used_at or "")}
                       for p in store().passes.everywhere(person)]}


def erase(ctx: Context, person: UUID) -> int:
    found = store().passes.everywhere(person)
    for p in found:
        p.holder_name = ""
        store().passes.save(p)
    return len(found)
