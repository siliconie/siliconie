"""Work the platform does on its own, as jobs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command

from ..application import claims
from ..application.claims import REMIND


@dataclass
class Reminder:
    id: UUID
    valid_until: str
    expired: bool


@command(REMIND, permission=REMIND, internal=True)
def remind(ctx: Context, data: Reminder) -> dict[str, Any]:
    """Say that a verification ends soon, or has."""
    return {"outcome": claims.remind(ctx, data.id, data.valid_until, data.expired)}


OPERATIONS = [remind]
INTERNAL = [REMIND]
