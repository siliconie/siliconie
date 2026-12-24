"""Work the platform does on its own, as jobs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command

from ..application import applying
from ..application.applying import EXPIRE

INTERNAL = [EXPIRE]


@dataclass
class Due:
    id: UUID


@command(EXPIRE, permission=EXPIRE, internal=True)
def expire(ctx: Context, data: Due) -> dict[str, Any]:
    """The day after an offer's last day: an offer still unanswered runs out."""
    return {"outcome": applying.expire_due(ctx, data.id)}


OPERATIONS = [expire]
