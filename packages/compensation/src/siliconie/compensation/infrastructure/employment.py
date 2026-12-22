"""Where employment is installed, managers propose pay for their team, and base pay is checked against the pay range
of the job of the person's current position (positions)."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.employment.interface import api as employment
from siliconie.kernel import plugin
from siliconie.positions.interface import api as positions

from ..application.ports import Staff

CURRENT = ("active", "suspended")


@plugin("compensation_staff", default=True)
class People(Staff):
    def team_of(self, place: UUID, manager: UUID) -> list[UUID]:
        return employment.team_of(place, manager)

    def pay_range(self, place: UUID, person: UUID) -> dict[str, Any] | None:
        found = employment.of_person(place, person)
        for m in (found or {}).get("employments", []):
            if m["status"] in CURRENT:
                p = positions.position(m["position"])
                if p and (p["pay_min"] is not None or p["pay_max"] is not None):
                    return {"pay_min": p["pay_min"], "pay_max": p["pay_max"], "currency": p["currency"],
                            "job": p["job_title"]}
        return None


PLUGINS = [People]
LISTENERS: list[Any] = []
