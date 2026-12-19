"""Work the platform does on its own, as jobs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command

from ..application import records
from ..application.records import REMIND


@dataclass
class Reminder:
    id: UUID
    expires_on: str
    expired: bool


@command(REMIND, permission=REMIND, internal=True)
def remind(ctx: Context, data: Reminder) -> dict[str, Any]:
    """Say that a record expires soon, or that it has."""
    return {"outcome": records.remind(ctx, data.id, data.expires_on, data.expired)}


OPERATIONS = [remind]
INTERNAL = [REMIND]
