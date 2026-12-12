"""What anyone may see: a shipment by its tracking code, and the carriers shops may choose."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from siliconie.kernel import Context, Limit, Page, page_of, query

from ..application import shipments
from ..application.ports import store
from . import shapes

LOOK = "logistics.public"
LOOK_LIMIT = (Limit(60, 60, per="address"),)


@dataclass
class ByCode:
    code: str


@query("logistics.track", permission=LOOK, anonymous=True, limits=LOOK_LIMIT)
def track(ctx: Context, data: ByCode) -> dict[str, Any]:
    """Where a shipment is: its status and steps, from and to which district and region. No names or phones."""
    s, steps = shipments.track(data.code)
    carrier = store().carriers.get(s.carrier_id) if s.carrier_id else None
    return shapes.tracked(s, steps, carrier.name if carrier else "")


@query("logistics.carriers", permission=LOOK, anonymous=True, limits=LOOK_LIMIT)
def carriers(ctx: Context, data: Page) -> dict[str, Any]:
    """Carriers that take deliveries from shops, with where they go."""
    s = store()

    def shape(c) -> dict[str, Any]:
        zones = [z for z in s.zones.of(c.container_id) if z.active]
        return {**shapes.carrier(c), "regions": sorted({r for z in zones for r in z.regions})}

    return page_of(ctx, lambda after, limit: s.carriers.public(after, limit), data, shape)


OPERATIONS = [track, carriers]
