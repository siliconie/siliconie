"""Work the platform does on its own, as jobs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command

from ..application import papers
from ..application.papers import EXPIRE, REMIND


@dataclass
class Due:
    id: UUID
    end_on: str


@command(EXPIRE, permission=EXPIRE, internal=True)
def expire(ctx: Context, data: Due) -> dict[str, Any]:
    """The day after a contract's end: it ends, unless it was changed since."""
    return {"outcome": papers.expire(ctx, data.id, data.end_on)}


@command(REMIND, permission=REMIND, internal=True)
def remind(ctx: Context, data: Due) -> dict[str, Any]:
    """Some days before a contract ends: its employment's manager is told."""
    return {"outcome": papers.remind(ctx, data.id, data.end_on)}


OPERATIONS = [expire, remind]
INTERNAL = [EXPIRE, REMIND]
