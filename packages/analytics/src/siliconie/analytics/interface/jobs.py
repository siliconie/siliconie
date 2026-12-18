"""Work analytics does on its own, every night."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from siliconie.kernel import Context, command

from ..application import rollups

NIGHTLY = "analytics.nightly"


@dataclass
class Nothing:
    pass


@command(NIGHTLY, permission=NIGHTLY, internal=True)
def nightly(ctx: Context, data: Nothing) -> dict[str, Any]:
    """Count yesterday and today again, rebuild the pairs recommendations use, and prune old raw events."""
    return rollups.nightly(ctx)


OPERATIONS = [nightly]
INTERNAL = [NIGHTLY]
