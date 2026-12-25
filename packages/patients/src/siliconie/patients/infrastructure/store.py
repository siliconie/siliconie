"""Patients' records in Django."""
from __future__ import annotations

from dataclasses import fields
from typing import Any
from uuid import UUID

from django.db.models import F, Q

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


def _out(entity: Any, row: Any) -> Any:
    return entity(**{f.name: getattr(row, f.name) for f in fields(entity)}) if row is not None else None


def _values(item: Any) -> dict[str, Any]:
    return {f.name: getattr(item, f.name) for f in fields(item)}


class Patients:
    def get(self, key: UUID) -> e.Patient | None:
        return _out(e.Patient, m.Patient.objects.filter(id=key).first())

    def locked(self, key: UUID) -> e.Patient | None:
        return _out(e.Patient, m.Patient.objects.select_for_update().filter(id=key).first())

    def by_number(self, place: UUID, number: str) -> e.Patient | None:
        return _out(e.Patient, m.Patient.objects.filter(container_id=place, number__iexact=number).first())

    def find(self, place: UUID, words: str, *, active: bool | None = True, limit: int = 50) -> list[e.Patient]:
        rows = m.Patient.objects.filter(container_id=place)
        if active is not None:
            rows = rows.filter(active=active)
        for w in words.split()[:5]:
            rows = rows.filter(Q(name__icontains=w) | Q(number__iexact=w) | Q(phone__icontains=w)
                               | Q(national_id__iexact=w))
        return [_out(e.Patient, x) for x in rows.order_by("name", "id")[:limit]]

    def of_person(self, person: UUID) -> list[e.Patient]:
        return [_out(e.Patient, x) for x in m.Patient.objects.filter(person_id=person).order_by("created_at")[:100]]

    def add(self, x: e.Patient) -> None:
        m.Patient.objects.create(**_values(x))

    def save(self, x: e.Patient) -> None:
        values = _values(x)
        values.pop("id")
        m.Patient.objects.filter(id=x.id).update(**values)

    def next_number(self, place: UUID) -> int:
        m.Counter.objects.get_or_create(container_id=place)
        m.Counter.objects.filter(container_id=place).update(last=F("last") + 1)
        return m.Counter.objects.get(container_id=place).last


class Accesses:
    def add(self, x: e.Access) -> None:
        m.Access.objects.create(**_values(x))

    def of(self, patient: UUID, limit: int = 200) -> list[e.Access]:
        return [_out(e.Access, x) for x in m.Access.objects.filter(patient_id=patient).order_by("-at")[:limit]]

    def by(self, place: UUID, person: UUID, limit: int = 200) -> list[e.Access]:
        return [_out(e.Access, x) for x in m.Access.objects.filter(container_id=place, by=person).order_by("-at")[:limit]]


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.patients = Patients()
        self.accesses = Accesses()
