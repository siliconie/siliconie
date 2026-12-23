"""Work the platform does on its own, as jobs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command

from ..application import booking, planning
from ..application.booking import EXPIRE
from ..application.planning import REMIND

INTERNAL = [REMIND, EXPIRE]


@dataclass
class Starts:
    id: UUID
    starts_at: str


@command(REMIND, permission=REMIND, internal=True)
def remind(ctx: Context, data: Starts) -> dict[str, Any]:
    """A day before an event: people holding seats are reminded, unless it moved since."""
    return {"outcome": planning.remind(ctx, data.id, data.starts_at)}


@dataclass
class Held:
    id: UUID


@command(EXPIRE, permission=EXPIRE, internal=True)
def expire(ctx: Context, data: Held) -> dict[str, Any]:
    """Half an hour after seats were taken: if the payment wasn't confirmed, they go back on sale."""
    return {"outcome": booking.expire(ctx, data.id)}


OPERATIONS = [remind, expire]
