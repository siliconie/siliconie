"""Employment's records in Django."""
from __future__ import annotations

from collections.abc import Collection
from dataclasses import fields
from datetime import date
from typing import Any
from uuid import UUID

from django.db.models import F, Q

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


class _Rows:
    def __init__(self, model: Any, entity: Any, keys: dict[str, str] | None = None) -> None:
        self.model, self.entity = model, entity
        self.names = [f.name for f in fields(entity)]
        self.keys = keys or {}

    def out(self, row: Any) -> Any:
        return self.entity(**{k: getattr(row, self.keys.get(k, k)) for k in self.names}) if row is not None else None

    def all(self, rows: Any) -> list[Any]:
        return [self.out(r) for r in rows]

    def values(self, item: Any) -> dict[str, Any]:
        return {self.keys.get(k, k): getattr(item, k) for k in self.names}

    def get(self, key: UUID) -> Any:
        return self.out(self.model.objects.filter(id=key).first())

    def locked(self, key: UUID) -> Any:
        return self.out(self.model.objects.select_for_update().filter(id=key).first())

    def many(self, ids: Collection[UUID]) -> list[Any]:
        return self.all(self.model.objects.filter(id__in=list(ids)).order_by("id"))

    def add(self, item: Any) -> None:
        self.model.objects.create(**self.values(item))

    def save(self, item: Any) -> None:
        values = self.values(item)
        values.pop("id")
        self.model.objects.filter(id=item.id).update(**values)

    def remove(self, key: UUID) -> None:
        self.model.objects.filter(id=key).delete()


class Employees(_Rows):
    def of_person(self, place: UUID, person_id: UUID) -> e.Employee | None:
        return self.out(m.Employee.objects.filter(container_id=place, person_id=person_id).first())

    def everywhere(self, person_id: UUID) -> list[e.Employee]:
        return self.all(m.Employee.objects.filter(person_id=person_id).order_by("id"))

    def people_of(self, place: UUID) -> list[UUID]:
        return list(m.Employee.objects.filter(container_id=place).values_list("person_id", flat=True)[:5000])

    def by_number(self, place: UUID, number: str) -> e.Employee | None:
        return self.out(m.Employee.objects.filter(container_id=place, number__iexact=number).first())

    def page(self, place: UUID, after: str | None, limit: int, *, status: str = "", text: str = "",
             people: Collection[UUID] | None = None) -> list[e.Employee]:
        rows = m.Employee.objects.filter(container_id=place)
        if status:
            rows = rows.filter(status=status)
        if text:
            match = Q(number__icontains=text) | Q(work_email__icontains=text)
            rows = rows.filter(match | Q(person_id__in=list(people or [])))
        if after:
            rows = rows.filter(number__gt=after)
        return self.all(rows.order_by("number")[:limit])

    def next_number(self, place: UUID) -> int:
        m.Sequence.objects.get_or_create(container_id=place)
        m.Sequence.objects.filter(container_id=place).update(last=F("last") + 1)
        return m.Sequence.objects.select_for_update().get(container_id=place).last


class Employments(_Rows):
    def of(self, employee_id: UUID) -> list[e.Employment]:
        return self.all(m.Employment.objects.filter(employee_id=employee_id).order_by("-start_on", "-created_at"))

    def current(self, employee_id: UUID) -> list[e.Employment]:
        rows = m.Employment.objects.filter(employee_id=employee_id).exclude(status=e.ENDED)
        return self.all(rows.order_by("-start_on"))

    def holding(self, position_ids: Collection[UUID]) -> list[e.Employment]:
        rows = m.Employment.objects.filter(position_id__in=list(position_ids)).exclude(status=e.ENDED)
        return self.all(rows.order_by("start_on", "id"))

    def managed_by(self, place: UUID, manager_id: UUID) -> list[e.Employment]:
        rows = m.Employment.objects.filter(container_id=place, manager_id=manager_id, status=e.ACTIVE)
        return self.all(rows.order_by("start_on", "id"))

    def in_place(self, place: UUID, *, statuses: Collection[str] = ()) -> list[e.Employment]:
        rows = m.Employment.objects.filter(container_id=place)
        if statuses:
            rows = rows.filter(status__in=list(statuses))
        return self.all(rows.order_by("start_on", "id"))


class Contracts(_Rows):
    def of(self, employment_ids: Collection[UUID]) -> list[e.Contract]:
        rows = m.Contract.objects.filter(employment_id__in=list(employment_ids))
        return self.all(rows.order_by("-start_on", "-created_at"))

    def ending(self, place: UUID, by: date) -> list[e.Contract]:
        rows = m.Contract.objects.filter(container_id=place, status=e.ACTIVE, end_on__isnull=False, end_on__lte=by)
        return self.all(rows.order_by("end_on", "id"))


class Events(_Rows):
    def of(self, employment_ids: Collection[UUID]) -> list[e.Event]:
        return self.all(m.Event.objects.filter(employment_id__in=list(employment_ids)).order_by("on", "at"))

    def by_person(self, person_id: UUID) -> list[e.Event]:
        return self.all(m.Event.objects.filter(by=person_id).order_by("id"))


class Warnings(_Rows):
    def of(self, employee_id: UUID) -> list[e.Warning]:
        return self.all(m.Warning.objects.filter(employee_id=employee_id).order_by("-issued_on", "-created_at"))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.employees = Employees(m.Employee, e.Employee)
        self.employments = Employments(m.Employment, e.Employment)
        self.contracts = Contracts(m.Contract, e.Contract)
        self.events = Events(m.Event, e.Event)
        self.warnings = Warnings(m.Warning, e.Warning)
