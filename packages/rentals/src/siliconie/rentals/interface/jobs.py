"""Work the platform does on its own, as jobs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command

from ..application import leasing
from ..application.leasing import BILL

INTERNAL = [BILL]


@dataclass
class Due:
    id: UUID
    period: str


@command(BILL, permission=BILL, internal=True)
def bill(ctx: Context, data: Due) -> dict[str, Any]:
    """Some days before a month's rent is due: bill it, and plan the next month."""
    return {"outcome": leasing.bill_due(ctx, data.id, data.period)}


OPERATIONS = [bill]
