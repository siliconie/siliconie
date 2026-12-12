"""Work the platform does on its own, as jobs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command

from ..application import orders
from ..application.orders import EXPIRE


@dataclass
class ById:
    id: UUID


@command(EXPIRE, permission=EXPIRE, internal=True)
def expire(ctx: Context, data: ById) -> dict[str, Any]:
    """When an order's time to be paid runs out, cancel it if nobody paid."""
    return {"outcome": orders.expire(ctx, data.id)}


OPERATIONS = [expire]
INTERNAL = [EXPIRE]
