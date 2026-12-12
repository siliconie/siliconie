"""Work the platform does on its own, as jobs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command

from ..application import listings
from ..application.ports import store

REBUILD = "surfacing.rebuild"


@dataclass
class From:
    after: UUID | None = None
    limit: int = 500


@command(REBUILD, permission=REBUILD, internal=True)
def rebuild(ctx: Context, data: From) -> dict[str, Any]:
    """Read every listed thing again (from ``after``, ``limit`` at a time), to repair the search."""
    found = store().listings.all_ids(data.after, max(1, min(data.limit, 2000)))
    for x in found:
        listings.refresh(x.source_type, x.source_id)
        listings.rescore(x.id)
    return {"refreshed": len(found), "next": found[-1].id if len(found) == data.limit else None}


OPERATIONS = [rebuild]
INTERNAL = [REBUILD]
