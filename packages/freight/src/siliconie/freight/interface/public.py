"""What anyone may see: a booking's progress by its bill number."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from siliconie.kernel import Context, Limit, query

from ..application import bookings
from . import shapes

LOOK = "freight.public"
PLACES = ("carrier", "shipper")  # the places named beside their ids in each answer


@dataclass
class ByBill:
    bill_number: str


@query("freight.track", permission=LOOK, anonymous=True, limits=(Limit(60, 60, per="address"),))
def track(ctx: Context, data: ByBill) -> dict[str, Any]:
    """Where a booking is, by its bill of lading or air waybill number. No names, cargo or money."""
    found = shapes.tracked(bookings.track(data.bill_number))
    return shapes.named(found, *PLACES)


OPERATIONS = [track]
