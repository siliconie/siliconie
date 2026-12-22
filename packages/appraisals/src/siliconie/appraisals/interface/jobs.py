"""Work the platform does on its own, as jobs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command

from ..application import cycles
from ..application.cycles import REMIND


@dataclass
class Of:
    id: UUID


@command(REMIND, permission=REMIND, internal=True)
def remind(ctx: Context, data: Of) -> dict[str, Any]:
    """Three days before a cycle is due: everyone with reviews still to write is told."""
    return {"reminded": cycles.remind(ctx, data.id)}


OPERATIONS = [remind]
INTERNAL = [REMIND]
