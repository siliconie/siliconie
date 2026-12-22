"""Who holds each position, for positions: the people whose employment there is active or suspended. And when a
position stops granting a role, its holders lose it."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, on, plugin
from siliconie.positions.interface.holders import Holders

from ..application import staff
from ..application.ports import store


@plugin("employment_holders", default=True)
class Employed(Holders):
    def holders(self, position_ids: list[UUID]) -> dict[UUID, list[UUID]]:
        found = store().employments.holding(position_ids)
        people = {x.id: x.person_id for x in store().employees.many({m.employee_id for m in found})}
        out: dict[UUID, list[UUID]] = {}
        for m in found:
            out.setdefault(m.position_id, []).append(people[m.employee_id])
        return out


@on("positions.position.changed")
def position_changed(ctx: Context, event: Any) -> None:
    staff.follow_position(ctx, event.position, list(event.roles or []))


PLUGINS = [Employed]
LISTENERS = [position_changed]
