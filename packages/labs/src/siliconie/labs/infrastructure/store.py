"""Labs' records in Django, and patients and visits from their packages."""
from __future__ import annotations

from dataclasses import fields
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


class Tests:
    def get(self, key: UUID) -> e.Test | None:
        return _out(e.Test, m.Test.objects.filter(id=key).first())

    def by_code(self, place: UUID, code: str) -> e.Test | None:
        return _out(e.Test, m.Test.objects.filter(container_id=place, code=code).first())

    def of(self, place: UUID, *, active: bool | None = True) -> list[e.Test]:
        rows = m.Test.objects.filter(container_id=place)
        if active is not None:
            rows = rows.filter(active=active)
        return [_out(e.Test, x) for x in rows.order_by("code")[:1000]]

    def add(self, x: e.Test) -> None:
        m.Test.objects.create(**_values(x))

    def save(self, x: e.Test) -> None:
        values = _values(x)
        values.pop("id")
        m.Test.objects.filter(id=x.id).update(**values)


class Orders:
    def get(self, key: UUID) -> e.Order | None:
        return _out(e.Order, m.Order.objects.filter(id=key).first())

    def locked(self, key: UUID) -> e.Order | None:
        return _out(e.Order, m.Order.objects.select_for_update().filter(id=key).first())

    def of_place(self, place: UUID, statuses: Collection[str], limit: int = 200) -> list[e.Order]:
        rows = m.Order.objects.filter(container_id=place, status__in=list(statuses)).order_by("created_at")
        return [_out(e.Order, x) for x in rows[:limit]]

    def of_patient(self, patient: UUID, limit: int = 100) -> list[e.Order]:
        rows = m.Order.objects.filter(patient_id=patient).order_by("-created_at")[:limit]
        return [_out(e.Order, x) for x in rows]

    def add(self, x: e.Order) -> None:
        m.Order.objects.create(**_values(x))

    def save(self, x: e.Order) -> None:
        values = _values(x)
        values.pop("id")
        m.Order.objects.filter(id=x.id).update(**values)

    def next_number(self, place: UUID, year: int) -> int:
        m.Counter.objects.get_or_create(container_id=place, year=year)
        m.Counter.objects.filter(container_id=place, year=year).update(last=F("last") + 1)
        return m.Counter.objects.get(container_id=place, year=year).last


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.tests = Tests()
        self.orders = Orders()


@plugin("health", default=True)
class FromHealth(Health):
    def visit(self, place: UUID, visit: UUID) -> dict[str, Any] | None:
        return visits.visit(place, visit)

    def of_person(self, place: UUID, person: UUID) -> list[UUID]:
        return patients.of_person(place, person)

    def looked(self, ctx: Any, patient: UUID, what: str, note: str) -> None:
        patients.looked(ctx, patient, what, note)
