"""Insurance's records in Django, and patients and visits from their packages."""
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


class Schemes(_Rows):
    model, entity = m.Scheme, e.Scheme

    def of(self, place: UUID) -> list[e.Scheme]:
        return [_out(e.Scheme, x) for x in m.Scheme.objects.filter(container_id=place).order_by("name")[:500]]


class Covers(_Rows):
    model, entity = m.Cover, e.Cover

    def of_patient(self, patient: UUID) -> list[e.Cover]:
        return [_out(e.Cover, x) for x in m.Cover.objects.filter(patient_id=patient).order_by("valid_from")[:100]]

    def by_member(self, scheme: UUID, member_number: str) -> e.Cover | None:
        return _out(e.Cover, m.Cover.objects.filter(scheme_id=scheme, member_number__iexact=member_number).first())


class Claims(_Rows):
    model, entity = m.Claim, e.Claim

    def locked(self, key: UUID) -> e.Claim | None:
        return _out(e.Claim, m.Claim.objects.select_for_update().filter(id=key).first())

    def of_place(self, place: UUID, statuses: Collection[str], scheme: UUID | None = None,
                 limit: int = 500) -> list[e.Claim]:
        rows = m.Claim.objects.filter(container_id=place, status__in=list(statuses))
        if scheme is not None:
            rows = rows.filter(scheme_id=scheme)
        return [_out(e.Claim, x) for x in rows.order_by("created_at")[:limit]]

    def of_visit(self, visit: UUID) -> list[e.Claim]:
        return [_out(e.Claim, x) for x in m.Claim.objects.filter(visit_id=visit)]

    def next_number(self, place: UUID, year: int) -> int:
        m.Counter.objects.get_or_create(container_id=place, year=year)
        m.Counter.objects.filter(container_id=place, year=year).update(last=F("last") + 1)
        return m.Counter.objects.get(container_id=place, year=year).last


class Bills:
    def of_visit(self, visit: UUID) -> e.Bill | None:
        return _out(e.Bill, m.Bill.objects.filter(visit_id=visit).first())

    def add(self, x: e.Bill) -> None:
        m.Bill.objects.create(**_values(x))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.bills = Bills()
        self.schemes = Schemes()
        self.covers = Covers()
        self.claims = Claims()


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
