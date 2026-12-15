"""Freight's records in Django."""
from __future__ import annotations

from dataclasses import fields
from datetime import datetime
from uuid import UUID

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


def _record(row) -> e.Booking:
    values = {f.name: getattr(row, f.name) for f in fields(e.Booking)}
    if isinstance(values["departs_at"], str):
        values["departs_at"] = datetime.fromisoformat(values["departs_at"])
    return e.Booking(**values)


def _values(item: e.Booking) -> dict:
    return {f.name: getattr(item, f.name) for f in fields(item) if f.name != "id"}


class Bookings:
    def get(self, booking_id: UUID) -> e.Booking | None:
        r = m.Booking.objects.filter(id=booking_id).first()
        return _record(r) if r else None

    def locked(self, booking_id: UUID) -> e.Booking | None:
        r = m.Booking.objects.select_for_update().filter(id=booking_id).first()
        return _record(r) if r else None

    def by_bill(self, bill_number: str) -> e.Booking | None:
        r = m.Booking.objects.filter(bill_number=bill_number).exclude(bill_number="").first()
        return _record(r) if r else None

    def add(self, item: e.Booking) -> None:
        m.Booking.objects.create(id=item.id, **_values(item))

    def save(self, item: e.Booking) -> None:
        m.Booking.objects.filter(id=item.id).update(**_values(item))

    def _page(self, rows, status: str, after: UUID | None, limit: int) -> list[e.Booking]:
        if status:
            rows = rows.filter(status=status)
        if after:
            rows = rows.filter(id__lt=after)
        return [_record(r) for r in rows.order_by("-id")[:limit]]

    def of_shipper(self, place: UUID, status: str, after: UUID | None, limit: int) -> list[e.Booking]:
        return self._page(m.Booking.objects.filter(shipper_id=place), status, after, limit)

    def of_carrier(self, place: UUID, status: str, after: UUID | None, limit: int) -> list[e.Booking]:
        return self._page(m.Booking.objects.filter(container_id=place), status, after, limit)


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.bookings = Bookings()
