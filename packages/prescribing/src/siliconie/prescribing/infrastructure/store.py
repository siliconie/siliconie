"""Prescribing's records in Django, and patients and visits from their packages."""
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


def _out(row: Any) -> e.Prescription | None:
    return e.Prescription(**{f.name: getattr(row, f.name) for f in fields(e.Prescription)}) if row else None


class Prescriptions:
    def get(self, key: UUID) -> e.Prescription | None:
        return _out(m.Prescription.objects.filter(id=key).first())

    def locked(self, key: UUID) -> e.Prescription | None:
        return _out(m.Prescription.objects.select_for_update().filter(id=key).first())

    def of_place(self, place: UUID, statuses: Collection[str], limit: int = 200) -> list[e.Prescription]:
        rows = m.Prescription.objects.filter(container_id=place, status__in=list(statuses))
        return [_out(x) for x in rows.order_by("created_at")[:limit]]

    def of_patient(self, patient: UUID, limit: int = 100) -> list[e.Prescription]:
        rows = m.Prescription.objects.filter(patient_id=patient).order_by("-created_at")[:limit]
        return [_out(x) for x in rows]

    def add(self, x: e.Prescription) -> None:
        m.Prescription.objects.create(**{f.name: getattr(x, f.name) for f in fields(x)})

    def save(self, x: e.Prescription) -> None:
        values = {f.name: getattr(x, f.name) for f in fields(x)}
        values.pop("id")
        m.Prescription.objects.filter(id=x.id).update(**values)

    def next_number(self, place: UUID, year: int) -> int:
        m.Counter.objects.get_or_create(container_id=place, year=year)
        m.Counter.objects.filter(container_id=place, year=year).update(last=F("last") + 1)
        return m.Counter.objects.get(container_id=place, year=year).last


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.prescriptions = Prescriptions()


@plugin("health", default=True)
class FromHealth(Health):
    def visit(self, place: UUID, visit: UUID) -> dict[str, Any] | None:
        return visits.visit(place, visit)

    def allergies(self, place: UUID, patient: UUID) -> list[dict]:
        return patients.allergies(place, patient)

    def of_person(self, place: UUID, person: UUID) -> list[UUID]:
        return patients.of_person(place, person)

    def looked(self, ctx: Any, patient: UUID, what: str, note: str) -> None:
        patients.looked(ctx, patient, what, note)
