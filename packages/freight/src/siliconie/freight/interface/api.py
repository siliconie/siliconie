"""What other packages may use of freight.

    from siliconie.freight.interface import api as freight

    freight.booking(booking_id)   # as its carrier and shipper see it, or None
"""
from __future__ import annotations

from typing import Any

from ..application import bookings
from ..application.ports import BOOKING  # noqa: F401
from . import shapes


def booking(booking_id: Any) -> dict[str, Any] | None:
    try:
        return shapes.booking(bookings.get(booking_id))
    except Exception:
        return None
