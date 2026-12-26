"""Where sitelogs is installed, a site's period summary shows its defects."""
from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from siliconie.kernel import plugin
from siliconie.sitelogs.interface.sites import AboutSite

from ..application.ports import store


@plugin("defects", default=True)
class DefectsOfSite(AboutSite):
    key = "defects"

    def summary(self, place: UUID, site: UUID, first: date, last: date, tz: ZoneInfo) -> dict[str, Any]:
        rows = store().defects.of(place, status=None, about=f"sitelogs.site:{site}", trade=None, assignee=None)

        def day(at: Any) -> date | None:
            return at.astimezone(tz).date() if at else None

        return {"raised": sum(1 for d in rows if d.raised_at and first <= day(d.raised_at) <= last),
                "closed": sum(1 for d in rows if d.closed_at and first <= day(d.closed_at) <= last),
                "open": sum(1 for d in rows if d.status in ("open", "fixed")),
                "overdue": sum(1 for d in rows if d.status == "open" and d.due_on and d.due_on < last)}


PLUGINS = [DefectsOfSite]
LISTENERS: list[Any] = []
