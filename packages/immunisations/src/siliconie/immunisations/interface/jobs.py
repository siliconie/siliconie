"""Work the platform does on its own, as jobs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command

from ..application import giving
from ..application.giving import REMIND


@dataclass
class Reminder:
    patient: UUID
    vaccine: UUID
    dose: int


@command(REMIND, permission=REMIND, internal=True)
def remind(ctx: Context, data: Reminder) -> dict[str, Any]:
    """A few days before a dose's day: remind whoever the record is linked to, if it is still not given."""
    return {"outcome": giving.remind(ctx, data.patient, data.vaccine, data.dose)}


OPERATIONS = [remind]
INTERNAL = [REMIND]
