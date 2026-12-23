"""Who came: the passes package says when an event's pass is let in, or an admission is undone."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, on

from ..domain import entities as e
from . import booking


@on("passes.admitted")
def admitted(ctx: Context, event: Any) -> None:
    if event.subject_kind == e.SUBJECT and event.subject_id is not None:
        booking.checked_in(event.subject_id, 1)


@on("passes.undone")
def undone(ctx: Context, event: Any) -> None:
    if event.subject_kind == e.SUBJECT and event.subject_id is not None:
        booking.checked_in(event.subject_id, -1)


LISTENERS = [admitted, undone]
