"""Work the platform does on its own, as jobs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command

from ..application import tenders
from ..application.tenders import CLOSE


@dataclass
class Deadline:
    id: UUID
    closes_at: str
    soon: bool


@command(CLOSE, permission=CLOSE, internal=True)
def close(ctx: Context, data: Deadline) -> dict[str, Any]:
    """Close a tender at its deadline, or a day before, remind those whose bid is still a draft."""
    return {"outcome": tenders.on_time(ctx, data.id, data.closes_at, data.soon)}


OPERATIONS = [close]
INTERNAL = [CLOSE]
