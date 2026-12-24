"""Work the platform does on its own, as jobs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command

from ..application import work
from ..application.work import REMIND

INTERNAL = [REMIND]


@dataclass
class Due:
    id: UUID
    due_on: str


@command(REMIND, permission=REMIND, internal=True)
def remind(ctx: Context, data: Due) -> dict[str, Any]:
    """The day before a task is due: the people doing it are reminded, unless it is done or its date moved."""
    return {"outcome": work.remind(ctx, data.id, data.due_on)}


OPERATIONS = [remind]
