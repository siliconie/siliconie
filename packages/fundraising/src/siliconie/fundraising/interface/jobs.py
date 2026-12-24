"""Work the platform does on its own, as jobs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command

from ..application import campaigns
from ..application.campaigns import CLOSE_DUE

INTERNAL = [CLOSE_DUE]


@dataclass
class Ends:
    id: UUID
    ends_at: str


@command(CLOSE_DUE, permission=CLOSE_DUE, internal=True)
def close_due(ctx: Context, data: Ends) -> dict[str, Any]:
    """At a campaign's end date: it closes, unless its date changed since."""
    return {"outcome": campaigns.close_due(ctx, data.id, data.ends_at)}


OPERATIONS = [close_due]
