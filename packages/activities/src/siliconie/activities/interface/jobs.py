"""Work the platform does on its own, as jobs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command

from ..application import activities
from ..application.activities import REMIND


@dataclass
class Reminder:
    id: UUID
    due_at: str


@command(REMIND, permission=REMIND, internal=True)
def remind(ctx: Context, data: Reminder) -> dict[str, Any]:
    """Say that an activity is due soon."""
    return {"outcome": activities.remind(ctx, data.id, data.due_at)}


OPERATIONS = [remind]
INTERNAL = [REMIND]
