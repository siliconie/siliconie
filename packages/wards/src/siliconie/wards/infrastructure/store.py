"""Wards' records in Django, and patients and visits from their packages."""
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


class _Rows:
    model: Any
    entity: Any

    def get(self, key: UUID) -> Any:
        return _out(self.entity, self.model.objects.filter(id=key).first())

    def add(self, x: Any) -> None:
        self.model.objects.create(**_values(x))

    def save(self, x: Any) -> None:
        values = _values(x)
        values.pop("id")
        self.model.objects.filter(id=x.id).update(**values)


class Wards(_Rows):
    model, entity = m.Ward, e.Ward

    def of(self, place: UUID) -> list[e.Ward]:
        return [_out(e.Ward, x) for x in m.Ward.objects.filter(container_id=place).order_by("name")[:500]]


class Beds(_Rows):
    model, entity = m.Bed, e.Bed

    def locked(self, key: UUID) -> e.Bed | None:
        return _out(e.Bed, m.Bed.objects.select_for_update().filter(id=key).first())

    def of_ward(self, ward: UUID) -> list[e.Bed]:
        return [_out(e.Bed, x) for x in m.Bed.objects.filter(ward_id=ward).order_by("label")[:1000]]

    def of_place(self, place: UUID) -> list[e.Bed]:
        return [_out(e.Bed, x) for x in m.Bed.objects.filter(container_id=place).order_by("label")[:5000]]


class Admissions(_Rows):
    model, entity = m.Admission, e.Admission

    def locked(self, key: UUID) -> e.Admission | None:
        return _out(e.Admission, m.Admission.objects.select_for_update().filter(id=key).first())

    def current_of_patient(self, place: UUID, patient: UUID) -> e.Admission | None:
        row = m.Admission.objects.filter(container_id=place, patient_id=patient, status=e.ADMITTED).first()
        return _out(e.Admission, row)

    def of_place(self, place: UUID, statuses: Collection[str], ward: UUID | None = None,
                 limit: int = 500) -> list[e.Admission]:
        rows = m.Admission.objects.filter(container_id=place, status__in=list(statuses))
        if ward is not None:
            rows = rows.filter(ward_id=ward)
        return [_out(e.Admission, x) for x in rows.order_by("admitted_at")[:limit]]

    def of_patient(self, patient: UUID, limit: int = 100) -> list[e.Admission]:
        rows = m.Admission.objects.filter(patient_id=patient).order_by("-admitted_at")[:limit]
        return [_out(e.Admission, x) for x in rows]

    def admitted_between(self, place: UUID, start: datetime, end: datetime) -> list[e.Admission]:
        rows = m.Admission.objects.filter(container_id=place, admitted_at__gte=start, admitted_at__lt=end)
        return [_out(e.Admission, x) for x in rows[:5000]]

    def discharged_between(self, place: UUID, start: datetime, end: datetime) -> list[e.Admission]:
        rows = m.Admission.objects.filter(container_id=place, status=e.DISCHARGED, discharged_at__gte=start,
                                          discharged_at__lt=end)
        return [_out(e.Admission, x) for x in rows[:5000]]

    def next_number(self, place: UUID, year: int) -> int:
        m.Counter.objects.get_or_create(container_id=place, year=year)
        m.Counter.objects.filter(container_id=place, year=year).update(last=F("last") + 1)
        return m.Counter.objects.get(container_id=place, year=year).last


class Rounds:
    def of_admission(self, admission: UUID) -> list[e.Round]:
        return [_out(e.Round, x) for x in m.Round.objects.filter(admission_id=admission).order_by("at")[:1000]]

    def add(self, x: e.Round) -> None:
        m.Round.objects.create(**_values(x))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.wards = Wards()
        self.beds = Beds()
        self.admissions = Admissions()
        self.rounds = Rounds()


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
