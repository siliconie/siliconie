"""Reports for a place's staff (``manage``): what people looked at, searched for and bought there."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from siliconie.kernel import Context, query

from ..application import reports

MANAGE = ["manage"]
REPORT = "analytics.report"
PERMISSIONS = [REPORT]


@dataclass
class Days:
    days: int = 30


@query("analytics.place.report", permission=REPORT, audiences=MANAGE)
def place_report(ctx: Context, data: Days) -> dict[str, Any]:
    """The place's last days: views, carts, purchases and revenue, a funnel, a day-by-day series, its most seen
    and most bought things, and what people searched for, including searches that found nothing."""
    return reports.place(ctx.container.id, data.days)


OPERATIONS = [place_report]
