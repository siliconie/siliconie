"""Work affiliates does on its own: a commission that waited out returns may be paid."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command

from ..application import commissions

MATURE = commissions.MATURE


@dataclass
class ById:
    id: UUID


@command(MATURE, permission=MATURE, internal=True)
def mature(ctx: Context, data: ById) -> dict[str, Any]:
    found = commissions.mature(ctx, data.id)
    return {"status": found.status if found else None}


OPERATIONS = [mature]
INTERNAL = [MATURE]
