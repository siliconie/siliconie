"""Work the platform does on its own, as jobs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command

from ..application import taking
from ..application.taking import EXPIRE

INTERNAL = [EXPIRE]


@dataclass
class Due:
    id: UUID


@command(EXPIRE, permission=EXPIRE, internal=True)
def expire(ctx: Context, data: Due) -> dict[str, Any]:
    """When an attempt's time is up, it is submitted as it stands."""
    return {"outcome": taking.expire_due(ctx, data.id)}


OPERATIONS = [expire]
