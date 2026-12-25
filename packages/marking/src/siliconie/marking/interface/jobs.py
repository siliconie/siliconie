"""Work the platform does on its own, as jobs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command

from ..application import marking
from ..application.marking import PURGE

INTERNAL = [PURGE]


@dataclass
class Purge:
    kind: str
    id: UUID


@command(PURGE, permission=PURGE, internal=True)
def purge(ctx: Context, data: Purge) -> dict[str, Any]:
    """Seven days after an exam or script went to the bin: gone for good, unless it was restored."""
    return {"outcome": marking.purge(data.kind, data.id)}


OPERATIONS = [purge]
