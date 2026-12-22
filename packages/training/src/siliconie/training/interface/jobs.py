"""Work the platform does on its own, as jobs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command

from ..application import enrolments
from ..application.enrolments import REMIND


@dataclass
class Of:
    id: UUID
    due_on: str


@command(REMIND, permission=REMIND, internal=True)
def remind(ctx: Context, data: Of) -> dict[str, Any]:
    """A week before training is due: the person is told, if they have not finished."""
    return {"reminded": enrolments.remind(ctx, data.id, data.due_on)}


OPERATIONS = [remind]
INTERNAL = [REMIND]
