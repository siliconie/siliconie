"""Work the platform does on its own, as jobs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command

from ..application import cases
from ..application.cases import CHECK


@dataclass
class Target:
    id: UUID
    target: str  # respond or resolve
    at: str


@command(CHECK, permission=CHECK, internal=True)
def check(ctx: Context, data: Target) -> dict[str, Any]:
    """At a target's time: keep that it was missed, and escalate."""
    return {"outcome": cases.check(ctx, data.id, data.target, data.at)}


OPERATIONS = [check]
INTERNAL = [CHECK]
