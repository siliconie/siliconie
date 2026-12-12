"""Work the platform does on its own, as jobs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command

from ..application import stock
from ..application.stock import EXPIRE, EXPIRING


@dataclass
class ByReference:
    reference: str


@command(EXPIRE, permission=EXPIRE, internal=True)
def expire(ctx: Context, data: ByReference) -> dict[str, Any]:
    """When a reservation's time is up, let go of what it still holds."""
    return {"released": stock.release(ctx, data.reference, only_expired=True)}


@dataclass
class ById:
    id: UUID


@command(EXPIRING, permission=EXPIRING, internal=True)
def warn(ctx: Context, data: ById) -> dict[str, Any]:
    """Some days before a batch expires, tell the place if any of it is left."""
    return {"outcome": stock.warn_expiring(ctx, data.id)}


OPERATIONS = [expire, warn]
INTERNAL = [EXPIRE, EXPIRING]
