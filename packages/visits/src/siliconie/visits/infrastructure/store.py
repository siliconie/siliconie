"""Visits' records in Django, and patients from the patients package."""
from __future__ import annotations

from dataclasses import fields
from typing import Any, Collection
from uuid import UUID

from django.db.models import F

from siliconie.kernel import plugin
from siliconie.patients.interface import api as patients

from ..application.ports import Patients, Store
from ..domain import entities as e
from . import models as m


def _out(row: Any) -> e.Visit | None:
    return e.Visit(**{f.name: getattr(row, f.name) for f in fields(e.Visit)}) if row is not None else None


class Visits:
    def get(self, key: UUID) -> e.Visit | None:
        return _out(m.Visit.objects.filter(id=key).first())

    def locked(self, key: UUID) -> e.Visit | None:
        return _out(m.Visit.objects.select_for_update().filter(id=key).first())

    def of_place(self, place: UUID, statuses: Collection[str], limit: int = 200) -> list[e.Visit]:
        rows = m.Visit.objects.filter(container_id=place, status__in=list(statuses))
        return [_out(x) for x in rows.order_by("arrived_at")[:limit]]

    def of_patient(self, patient: UUID, limit: int = 100) -> list[e.Visit]:
        return [_out(x) for x in m.Visit.objects.filter(patient_id=patient).order_by("-arrived_at")[:limit]]

    def add(self, x: e.Visit) -> None:
        m.Visit.objects.create(**{f.name: getattr(x, f.name) for f in fields(x)})

    def save(self, x: e.Visit) -> None:
        values = {f.name: getattr(x, f.name) for f in fields(x)}
        values.pop("id")
        m.Visit.objects.filter(id=x.id).update(**values)

    def next_number(self, place: UUID, year: int) -> int:
        m.Counter.objects.get_or_create(container_id=place, year=year)
        m.Counter.objects.filter(container_id=place, year=year).update(last=F("last") + 1)
        return m.Counter.objects.get(container_id=place, year=year).last


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.visits = Visits()


@plugin("patients", default=True)
class FromPatients(Patients):
    def exists(self, place: UUID, patient: UUID) -> bool:
        return patients.patient(place, patient) is not None

    def person_of(self, place: UUID, patient: UUID) -> UUID | None:
        return patients.person_of(place, patient)

    def of_person(self, place: UUID, person: UUID) -> list[UUID]:
        return patients.of_person(place, person)

    def looked(self, ctx: Any, patient: UUID, what: str, note: str) -> None:
        patients.looked(ctx, patient, what, note)
