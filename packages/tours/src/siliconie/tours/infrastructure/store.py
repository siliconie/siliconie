"""Tours' records in Django."""
from __future__ import annotations

from dataclasses import fields
from typing import Any
from uuid import UUID

from django.db.models import Sum

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


def _out(entity: Any, row: Any) -> Any:
    return entity(**{f.name: getattr(row, f.name) for f in fields(entity)}) if row is not None else None


def _values(item: Any) -> dict[str, Any]:
    return {f.name: getattr(item, f.name) for f in fields(item)}


class _Rows:
    model: Any
    entity: Any

    def get(self, key: UUID) -> Any:
        return _out(self.entity, self.model.objects.filter(id=key).first())

    def locked(self, key: UUID) -> Any:
        return _out(self.entity, self.model.objects.select_for_update().filter(id=key).first())

    def add(self, item: Any) -> None:
        self.model.objects.create(**_values(item))

    def save(self, item: Any) -> None:
        values = _values(item)
        values.pop("id")
        self.model.objects.filter(id=item.id).update(**values)


class Tours(_Rows):
    model, entity = m.Tour, e.Tour

    def of(self, place: UUID, *, status: str = "") -> list[e.Tour]:
        rows = m.Tour.objects.filter(container_id=place)
        if status:
            rows = rows.filter(status=status)
        return [_out(e.Tour, x) for x in rows.order_by("title", "id")[:500]]

    def with_slug(self, place: UUID, slug: str) -> e.Tour | None:
        return _out(e.Tour, m.Tour.objects.filter(container_id=place, slug=slug).first())


class Departures(_Rows):
    model, entity = m.Departure, e.Departure

    def of(self, tour: UUID) -> list[e.Departure]:
        return [_out(e.Departure, x) for x in m.Departure.objects.filter(tour_id=tour).order_by("starts_on", "id")]


class Bookings(_Rows):
    model, entity = m.Booking, e.Booking

    def of_departure(self, departure: UUID) -> list[e.Booking]:
        return [_out(e.Booking, x) for x in m.Booking.objects.filter(departure_id=departure).order_by("created_at")]

    def of_place(self, place: UUID, *, status: str = "") -> list[e.Booking]:
        rows = m.Booking.objects.filter(container_id=place)
        if status:
            rows = rows.filter(status=status)
        return [_out(e.Booking, x) for x in rows.order_by("-created_at")[:500]]

    def of_person(self, person: UUID) -> list[e.Booking]:
        return [_out(e.Booking, x) for x in m.Booking.objects.filter(person_id=person).order_by("-created_at")[:200]]

    def seats_taken(self, departure: UUID) -> int:
        found = m.Booking.objects.filter(departure_id=departure, status__in=e.TAKES_SEATS).aggregate(
            a=Sum("adults"), c=Sum("children"))
        return int(found["a"] or 0) + int(found["c"] or 0)

    def count(self, place: UUID, year: int) -> int:
        return m.Booking.objects.filter(container_id=place, reference__startswith=f"TR-{year}-").count()


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.tours = Tours()
        self.departures = Departures()
        self.bookings = Bookings()
