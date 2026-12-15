"""Schedules' records in Django. Capacity is kept as text in JSON, so decimals come back exact."""
from __future__ import annotations

from dataclasses import fields
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from django.db import IntegrityError, transaction

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m

_AMOUNTS = ("capacity", "held", "amounts")


def _out(value: dict) -> dict:
    return {k: str(v) for k, v in value.items()}


def _in(value: dict) -> dict:
    return {k: Decimal(str(v)) for k, v in (value or {}).items()}


def _record(cls, row):
    values = {f.name: getattr(row, f.name) for f in fields(cls)}
    return cls(**{k: _in(v) if k in _AMOUNTS else v for k, v in values.items()})


def _values(item, skip: tuple = ("id",)) -> dict:
    return {f.name: (_out(getattr(item, f.name)) if f.name in _AMOUNTS else getattr(item, f.name))
            for f in fields(item) if f.name not in skip}


class Timetables:
    def get(self, timetable_id: UUID) -> e.Timetable | None:
        r = m.Timetable.objects.filter(id=timetable_id).first()
        return _record(e.Timetable, r) if r else None

    def add(self, item: e.Timetable) -> None:
        m.Timetable.objects.create(id=item.id, **_values(item))

    def save(self, item: e.Timetable) -> None:
        m.Timetable.objects.filter(id=item.id).update(**_values(item))

    def of(self, container_id: UUID | None, service: str = "", *, public: bool = False) -> list[e.Timetable]:
        rows = m.Timetable.objects.filter(active=True)
        if container_id is not None:
            rows = rows.filter(container_id=container_id)
        if public:
            rows = rows.filter(public=True)
        if service:
            rows = rows.filter(service=service)
        return [_record(e.Timetable, r) for r in rows.order_by("name", "id")]


class Departures:
    def get(self, departure_id: UUID) -> e.Departure | None:
        r = m.Departure.objects.filter(id=departure_id).first()
        return _record(e.Departure, r) if r else None

    def locked(self, departure_id: UUID) -> e.Departure | None:
        r = m.Departure.objects.select_for_update().filter(id=departure_id).first()
        return _record(e.Departure, r) if r else None

    def ensure(self, item: e.Departure) -> None:
        if m.Departure.objects.filter(timetable_id=item.timetable_id, departs_at=item.departs_at).exists():
            return
        try:
            with transaction.atomic():
                m.Departure.objects.create(id=item.id, **_values(item))
        except IntegrityError:
            pass  # someone else made it at the same moment

    def add(self, item: e.Departure) -> None:
        m.Departure.objects.create(id=item.id, **_values(item))

    def save(self, item: e.Departure) -> None:
        m.Departure.objects.filter(id=item.id).update(**_values(item))

    def between(self, start: datetime, end: datetime, *, place: UUID | None = None, service: str = "",
                public: bool = False) -> list[e.Departure]:
        rows = m.Departure.objects.filter(departs_at__gte=start, departs_at__lt=end)
        if place is not None:
            rows = rows.filter(container_id=place)
        if public:
            rows = rows.filter(public=True)
        if service:
            rows = rows.filter(service=service)
        return [_record(e.Departure, r) for r in rows.order_by("departs_at", "id")]


class Holds:
    def get(self, hold_id: UUID) -> e.Hold | None:
        r = m.Hold.objects.filter(id=hold_id).first()
        return _record(e.Hold, r) if r else None

    def add(self, item: e.Hold) -> None:
        m.Hold.objects.create(id=item.id, **_values(item))

    def delete(self, hold_id: UUID) -> None:
        m.Hold.objects.filter(id=hold_id).delete()

    def of(self, departure_id: UUID) -> list[e.Hold]:
        return [_record(e.Hold, r) for r in m.Hold.objects.filter(departure_id=departure_id).order_by("created_at")]


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.timetables = Timetables()
        self.departures = Departures()
        self.holds = Holds()
