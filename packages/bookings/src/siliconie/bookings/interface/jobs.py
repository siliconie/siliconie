"""Work the platform does on its own, as jobs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command

from ..application import booking
from ..application.booking import EXPIRE, REMIND

INTERNAL = [EXPIRE, REMIND]


@dataclass
class Held:
    id: UUID


@command(EXPIRE, permission=EXPIRE, internal=True)
def expire(ctx: Context, data: Held) -> dict[str, Any]:
    """Half an hour after a booking with a deposit was made: if the payment wasn't confirmed, the slot is freed."""
    return {"outcome": booking.expire(ctx, data.id)}


@dataclass
class Due:
    id: UUID
    starts_at: str


@command(REMIND, permission=REMIND, internal=True)
def remind(ctx: Context, data: Due) -> dict[str, Any]:
    """The day before a booking: a reminder, unless it moved or was cancelled since."""
    return {"outcome": booking.remind(ctx, data.id, data.starts_at)}


OPERATIONS = [expire, remind]
