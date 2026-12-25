"""Work the platform does on its own, as jobs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command

from ..application import gifts
from ..application.gifts import EXPIRE

INTERNAL = [EXPIRE]


@dataclass
class Waiting:
    id: UUID


@command(EXPIRE, permission=EXPIRE, internal=True)
def expire(ctx: Context, data: Waiting) -> dict[str, Any]:
    """A day after an online gift was started: if its payment never came through, it is marked failed."""
    return {"outcome": gifts.expire(ctx, data.id)}


OPERATIONS = [expire]
