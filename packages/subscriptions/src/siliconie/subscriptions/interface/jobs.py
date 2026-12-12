"""Work the platform does on its own, as jobs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command

from ..application import subscribing

RENEW = subscribing.RENEW


@dataclass
class ById:
    id: UUID


@command(RENEW, permission=RENEW, internal=True)
def renew(ctx: Context, data: ById) -> dict[str, Any]:
    """At a period's end: charge the next period from the subscriber's credit, or end the subscription."""
    return {"outcome": subscribing.renew(ctx, data.id)}


OPERATIONS = [renew]
INTERNAL = [RENEW]
