"""Where sitelogs is installed, a site's period summary shows its inspections and their open actions."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from siliconie.kernel import plugin
from siliconie.sitelogs.interface.sites import AboutSite

from ..application.ports import store


@plugin("inspections", default=True)
class InspectionsOfSite(AboutSite):
    key = "inspections"

    def summary(self, place: UUID, site: UUID, first: date, last: date, tz: ZoneInfo) -> dict[str, Any]:
        start, end = datetime.combine(first, time.min, tz), datetime.combine(last + timedelta(days=1), time.min, tz)
        rows = [x for x in store().inspections.of(place, status=None, kind=None, about=f"sitelogs.site:{site}")
                if x.started_at and start <= x.started_at < end]
        done = [x for x in rows if x.status == "submitted"]
        scored = [x.score for x in done if x.score is not None]
        open_actions = sum(1 for x in rows for a in store().actions.of_inspection(x.id) if a.status != "verified")
        return {"inspections": len(rows), "submitted": len(done), "passed": sum(1 for x in done if x.passed),
                "critical_failed": sum(x.critical_failed for x in done),
                "average_score": round(sum(scored) / len(scored), 1) if scored else None,
                "open_actions": open_actions}


PLUGINS = [InspectionsOfSite]
LISTENERS: list[Any] = []
