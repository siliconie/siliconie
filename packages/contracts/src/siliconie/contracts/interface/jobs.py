"""Work the platform does on its own, as jobs."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command

from ..application import agreements, certificates
from ..application.agreements import DAY


@dataclass
class Day:
    id: UUID  # the contract, or for ``due`` the certificate
    what: str  # end, defects or due
    on: date


@command(DAY, permission=DAY, internal=True)
def remind(ctx: Context, data: Day) -> dict[str, Any]:
    """The day has come that work ends, the defects period is over, or a payment is due. Idle when it moved."""
    said = certificates.on_due(ctx, data.id, data.on) if data.what == "due" else \
        agreements.on_the_day(ctx, data.id, data.what, data.on)
    return {"said": said}


OPERATIONS = [remind]
INTERNAL = [DAY]
