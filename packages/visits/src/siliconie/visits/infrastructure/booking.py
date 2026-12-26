"""Where bookings is installed, a visit can start from an appointment."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.bookings.interface import api as diary
from siliconie.kernel import plugin

from ..application.ports import Bookings


@plugin("bookings", default=True)
class FromBookings(Bookings):
    def booking(self, place: UUID, booking: UUID) -> dict | None:
        return diary.booking(place, booking)

    def arrive(self, ctx: Any, booking: UUID) -> None:
        diary.arrive(ctx, booking)


PLUGINS = [FromBookings]
LISTENERS: list[Any] = []
