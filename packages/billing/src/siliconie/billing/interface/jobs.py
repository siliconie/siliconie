"""Work the platform does on its own, as jobs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command

from ..application import reminders
from ..application.invoices import OVERDUE, REMIND


@dataclass
class ById:
    id: UUID


@command(REMIND, permission=REMIND, internal=True)
def remind(ctx: Context, data: ById) -> dict[str, Any]:
    """A few days before an instalment is due, remind its customer."""
    return {"outcome": reminders.remind(ctx, data.id)}


@command(OVERDUE, permission=OVERDUE, internal=True)
def overdue(ctx: Context, data: ById) -> dict[str, Any]:
    """The day after an instalment was due, tell its customer and the person who issued it, once."""
    return {"outcome": reminders.overdue(ctx, data.id)}


OPERATIONS = [remind, overdue]
INTERNAL = [REMIND, OVERDUE]
