"""Work the platform does on its own, as jobs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command

from ..application import quoting
from ..application.quoting import EXPIRE

INTERNAL = [EXPIRE]


@dataclass
class One:
    id: UUID
    until: str


@command(EXPIRE, permission=EXPIRE, internal=True)
def expire(ctx: Context, data: One) -> dict[str, Any]:
    """After a quote's last day: it ran out if nobody answered."""
    return {"outcome": quoting.expire(ctx, data.id, data.until)}


OPERATIONS = [expire]
