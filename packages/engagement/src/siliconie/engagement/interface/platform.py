"""Moderation across the platform, for its moderators (``platform``): every report, of one place or all. Deciding
one is ``engagement.report.decide``, which platform moderators may use on any report."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, query

from ..application import moderation
from ..application.ports import MODERATE
from . import shapes

PLATFORM = ["platform"]
PERMISSIONS = [MODERATE]


@dataclass
class Reports:
    status: str = "open"  # empty: every status
    place: UUID | None = None
    before: str | None = None
    limit: int = 50


@query("engagement.report.list", permission=MODERATE, audiences=PLATFORM)
def reports(ctx: Context, data: Reports) -> dict[str, Any]:
    """Reports, newest first."""
    n = max(1, min(data.limit, 100))
    return shapes.page(shapes.reports(moderation.everywhere(data.status, data.place, data.before, n),
                                      moderator=True), n)


OPERATIONS = [reports]
