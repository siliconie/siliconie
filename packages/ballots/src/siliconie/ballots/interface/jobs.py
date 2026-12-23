"""Work the platform does on its own, as jobs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command

from ..application import ballots
from ..application.ballots import CLOSE_DUE, OPEN_DUE, REMIND

INTERNAL = [OPEN_DUE, CLOSE_DUE, REMIND]


@dataclass
class Due:
    id: UUID


@command(OPEN_DUE, permission=OPEN_DUE, internal=True)
def open_due(ctx: Context, data: Due) -> dict[str, Any]:
    """At a scheduled ballot's opening time: it opens, unless it was changed since."""
    return {"outcome": ballots.open_due(ctx, data.id)}


@command(CLOSE_DUE, permission=CLOSE_DUE, internal=True)
def close_due(ctx: Context, data: Due) -> dict[str, Any]:
    """At its closing time: it closes and is counted."""
    return {"outcome": ballots.close_due(ctx, data.id)}


@command(REMIND, permission=REMIND, internal=True)
def remind(ctx: Context, data: Due) -> dict[str, Any]:
    """A day before it closes: those who have not voted are reminded, where notifications is installed."""
    return {"outcome": ballots.remind(ctx, data.id)}


OPERATIONS = [open_due, close_due, remind]
