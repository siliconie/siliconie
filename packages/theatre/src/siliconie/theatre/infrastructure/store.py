"""Theatre's records in Django, and patients and visits from their packages."""
from __future__ import annotations

from dataclasses import fields
from datetime import datetime
from typing import Any, Collection
from uuid import UUID

from django.db.models import F

from siliconie.kernel import plugin
from siliconie.patients.interface import api as patients
from siliconie.visits.interface import api as visits

from ..application.ports import Health, Store
from ..domain import entities as e
from . import models as m


def _out(entity: Any, row: Any) -> Any:
    return entity(**{f.name: getattr(row, f.name) for f in fields(entity)}) if row is not None else None


def _values(x: Any) -> dict[str, Any]:
    return {f.name: getattr(x, f.name) for f in fields(x)}


class Rooms:
    def get(self, key: UUID) -> e.Room | None:
        return _out(e.Room, m.Room.objects.filter(id=key).first())

    def of(self, place: UUID) -> list[e.Room]:
        return [_out(e.Room, x) for x in m.Room.objects.filter(container_id=place).order_by("name")[:200]]

    def add(self, x: e.Room) -> None:
        m.Room.objects.create(**_values(x))

    def save(self, x: e.Room) -> None:
        values = _values(x)
        values.pop("id")
        m.Room.objects.filter(id=x.id).update(**values)


class Operations:
    def get(self, key: UUID) -> e.Operation | None:
        return _out(e.Operation, m.Operation.objects.filter(id=key).first())

    def locked(self, key: UUID) -> e.Operation | None:
        return _out(e.Operation, m.Operation.objects.select_for_update().filter(id=key).first())

    def between(self, place: UUID, start: datetime, end: datetime, room: UUID | None = None,
                statuses: Collection[str] | None = None) -> list[e.Operation]:
        rows = m.Operation.objects.filter(container_id=place, scheduled_at__gte=start, scheduled_at__lt=end)
        if room is not None:
            rows = rows.filter(room_id=room)
        if statuses is not None:
            rows = rows.filter(status__in=list(statuses))
        return [_out(e.Operation, x) for x in rows.order_by("scheduled_at")[:2000]]

    def of_patient(self, patient: UUID, limit: int = 100) -> list[e.Operation]:
        rows = m.Operation.objects.filter(patient_id=patient).order_by("-scheduled_at")[:limit]
        return [_out(e.Operation, x) for x in rows]

    def add(self, x: e.Operation) -> None:
        m.Operation.objects.create(**_values(x))

    def save(self, x: e.Operation) -> None:
        values = _values(x)
        values.pop("id")
        m.Operation.objects.filter(id=x.id).update(**values)

    def next_number(self, place: UUID, year: int) -> int:
        m.Counter.objects.get_or_create(container_id=place, year=year)
        m.Counter.objects.filter(container_id=place, year=year).update(last=F("last") + 1)
        return m.Counter.objects.get(container_id=place, year=year).last


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.rooms = Rooms()
        self.operations = Operations()


@plugin("health", default=True)
class FromHealth(Health):
    def patient(self, place: UUID, patient: UUID) -> dict[str, Any] | None:
        return patients.patient(place, patient)

    def visit(self, place: UUID, visit: UUID) -> dict[str, Any] | None:
        return visits.visit(place, visit)

    def of_person(self, place: UUID, person: UUID) -> list[UUID]:
        return patients.of_person(place, person)

    def looked(self, ctx: Any, patient: UUID, what: str, note: str) -> None:
        patients.looked(ctx, patient, what, note)
