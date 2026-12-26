"""Maternity's records in Django, and patients from their package."""
from __future__ import annotations

from dataclasses import fields
from typing import Any, Collection
from uuid import UUID

from django.db.models import F

from siliconie.kernel import plugin
from siliconie.patients.interface import api as patients

from ..application.ports import Health, Store
from ..domain import entities as e
from . import models as m


def _out(entity: Any, row: Any) -> Any:
    return entity(**{f.name: getattr(row, f.name) for f in fields(entity)}) if row is not None else None


def _values(x: Any) -> dict[str, Any]:
    return {f.name: getattr(x, f.name) for f in fields(x)}


class Pregnancies:
    def get(self, key: UUID) -> e.Pregnancy | None:
        return _out(e.Pregnancy, m.Pregnancy.objects.filter(id=key).first())

    def locked(self, key: UUID) -> e.Pregnancy | None:
        return _out(e.Pregnancy, m.Pregnancy.objects.select_for_update().filter(id=key).first())

    def ongoing_of(self, place: UUID, patient: UUID) -> e.Pregnancy | None:
        row = m.Pregnancy.objects.filter(container_id=place, patient_id=patient, status=e.ONGOING).first()
        return _out(e.Pregnancy, row)

    def of_place(self, place: UUID, statuses: Collection[str], limit: int = 2000) -> list[e.Pregnancy]:
        rows = m.Pregnancy.objects.filter(container_id=place, status__in=list(statuses)).order_by("edd")
        return [_out(e.Pregnancy, x) for x in rows[:limit]]

    def of_patient(self, patient: UUID, limit: int = 50) -> list[e.Pregnancy]:
        rows = m.Pregnancy.objects.filter(patient_id=patient).order_by("-opened_at")[:limit]
        return [_out(e.Pregnancy, x) for x in rows]

    def add(self, x: e.Pregnancy) -> None:
        m.Pregnancy.objects.create(**_values(x))

    def save(self, x: e.Pregnancy) -> None:
        values = _values(x)
        values.pop("id")
        m.Pregnancy.objects.filter(id=x.id).update(**values)

    def next_number(self, place: UUID, year: int) -> int:
        m.Counter.objects.get_or_create(container_id=place, year=year)
        m.Counter.objects.filter(container_id=place, year=year).update(last=F("last") + 1)
        return m.Counter.objects.get(container_id=place, year=year).last


class Contacts:
    def of_pregnancy(self, pregnancy: UUID) -> list[e.Contact]:
        rows = m.Contact.objects.filter(pregnancy_id=pregnancy).order_by("at")[:200]
        return [_out(e.Contact, x) for x in rows]

    def of_pregnancies(self, pregnancies: list[UUID]) -> list[e.Contact]:
        return [_out(e.Contact, x) for x in m.Contact.objects.filter(pregnancy_id__in=pregnancies)[:20000]]

    def add(self, x: e.Contact) -> None:
        m.Contact.objects.create(**_values(x))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.pregnancies = Pregnancies()
        self.contacts = Contacts()


@plugin("health", default=True)
class FromHealth(Health):
    def patient(self, place: UUID, patient: UUID) -> dict[str, Any] | None:
        return patients.patient(place, patient)

    def register(self, ctx: Any, given: dict[str, Any]) -> dict[str, Any]:
        return patients.register(ctx, given)

    def of_person(self, place: UUID, person: UUID) -> list[UUID]:
        return patients.of_person(place, person)

    def looked(self, ctx: Any, patient: UUID, what: str, note: str) -> None:
        patients.looked(ctx, patient, what, note)
