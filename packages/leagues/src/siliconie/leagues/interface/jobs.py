"""Work the platform does on its own, as jobs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command

from ..application import entering
from ..application.entering import EXPIRE

INTERNAL = [EXPIRE]


@dataclass
class Held:
    id: UUID


@command(EXPIRE, permission=EXPIRE, internal=True)
def expire(ctx: Context, data: Held) -> dict[str, Any]:
    """Half an hour after a paid entry was made: if its payment wasn't confirmed, the place is freed."""
    return {"outcome": entering.expire(ctx, data.id)}


OPERATIONS = [expire]
