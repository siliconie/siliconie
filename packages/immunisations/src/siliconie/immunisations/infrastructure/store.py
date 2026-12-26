"""Immunisations' records in Django, and patients from their package."""
from __future__ import annotations

from dataclasses import fields
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import plugin
from siliconie.patients.interface import api as patients

from ..application.ports import Health, Store
from ..domain import entities as e
from . import models as m


def _out(entity: Any, row: Any) -> Any:
    return entity(**{f.name: getattr(row, f.name) for f in fields(entity)}) if row is not None else None


def _values(x: Any) -> dict[str, Any]:
    return {f.name: getattr(x, f.name) for f in fields(x)}


def _save(model: Any, x: Any) -> None:
    values = _values(x)
    values.pop("id")
    model.objects.filter(id=x.id).update(**values)


class Vaccines:
    def get(self, key: UUID) -> e.Vaccine | None:
        return _out(e.Vaccine, m.Vaccine.objects.filter(id=key).first())

    def by_code(self, place: UUID, code: str) -> e.Vaccine | None:
        return _out(e.Vaccine, m.Vaccine.objects.filter(container_id=place, code=code).first())

    def of(self, place: UUID) -> list[e.Vaccine]:
        return [_out(e.Vaccine, x) for x in m.Vaccine.objects.filter(container_id=place, active=True).order_by("code")]

    def add(self, x: e.Vaccine) -> None:
        m.Vaccine.objects.create(**_values(x))

    def save(self, x: e.Vaccine) -> None:
        _save(m.Vaccine, x)


class Enrolments:
    def of_patient(self, place: UUID, patient: UUID) -> e.Enrolment | None:
        return _out(e.Enrolment, m.Enrolment.objects.filter(container_id=place, patient_id=patient).first())

    def of_place(self, place: UUID, limit: int = 5000) -> list[e.Enrolment]:
        return [_out(e.Enrolment, x) for x in m.Enrolment.objects.filter(container_id=place)[:limit]]

    def add(self, x: e.Enrolment) -> None:
        m.Enrolment.objects.create(**_values(x))


class Doses:
    def get(self, key: UUID) -> e.Dose | None:
        return _out(e.Dose, m.Dose.objects.filter(id=key).first())

    def locked(self, key: UUID) -> e.Dose | None:
        return _out(e.Dose, m.Dose.objects.select_for_update().filter(id=key).first())

    def of_patient(self, place: UUID, patient: UUID) -> list[e.Dose]:
        rows = m.Dose.objects.filter(container_id=place, patient_id=patient).order_by("given_on", "at")
        return [_out(e.Dose, x) for x in rows[:500]]

    def of_patients(self, place: UUID, patients_: list[UUID]) -> list[e.Dose]:
        rows = m.Dose.objects.filter(container_id=place, patient_id__in=patients_)
        return [_out(e.Dose, x) for x in rows[:50000]]

    def given_between(self, place: UUID, first: date, last: date) -> list[e.Dose]:
        rows = m.Dose.objects.filter(container_id=place, given_on__gte=first, given_on__lte=last)
        return [_out(e.Dose, x) for x in rows[:50000]]

    def add(self, x: e.Dose) -> None:
        m.Dose.objects.create(**_values(x))

    def save(self, x: e.Dose) -> None:
        _save(m.Dose, x)


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.vaccines = Vaccines()
        self.enrolments = Enrolments()
        self.doses = Doses()


@plugin("health", default=True)
class FromHealth(Health):
    def patient(self, place: UUID, patient: UUID) -> dict[str, Any] | None:
        return patients.patient(place, patient)

    def person_of(self, place: UUID, patient: UUID) -> UUID | None:
        return patients.person_of(place, patient)

    def of_person(self, place: UUID, person: UUID) -> list[UUID]:
        return patients.of_person(place, person)

    def looked(self, ctx: Any, patient: UUID, what: str, note: str) -> None:
        patients.looked(ctx, patient, what, note)
