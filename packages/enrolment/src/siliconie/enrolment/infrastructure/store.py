"""Enrolment's records in Django."""
from __future__ import annotations

from collections.abc import Collection
from dataclasses import fields
from typing import Any
from uuid import UUID

from django.db.models import Q

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


class _Rows:
    def __init__(self, model: Any, entity: Any) -> None:
        self.model, self.entity = model, entity
        self.names = [f.name for f in fields(entity)]

    def out(self, row: Any) -> Any:
        return self.entity(**{k: getattr(row, k) for k in self.names}) if row is not None else None

    def all(self, rows: Any) -> list[Any]:
        return [self.out(r) for r in rows]

    def values(self, item: Any) -> dict[str, Any]:
        return {k: getattr(item, k) for k in self.names}

    def get(self, key: UUID) -> Any:
        return self.out(self.model.objects.filter(id=key).first())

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


class Students(_Rows):
    def page(self, place: UUID, after: str | None, limit: int, *, words: str = "", active: bool | None = None,
             ids: Collection[UUID] | None = None) -> list[e.Student]:
        rows = m.Student.objects.filter(container_id=place)
        if active is not None:
            rows = rows.filter(active=active)
        if ids is not None:
            rows = rows.filter(id__in=list(ids))
        for word in words.split()[:5]:
            rows = rows.filter(Q(name__icontains=word) | Q(number__icontains=word) | Q(phone__icontains=word) | Q(
                email__icontains=word))
        if after:
            rows = rows.filter(id__lt=after)
        return self.all(rows.order_by("-id")[:limit])

    def by_number(self, place: UUID, number: str) -> e.Student | None:
        return self.out(m.Student.objects.filter(container_id=place, number=number).first())

    def from_application(self, application: UUID) -> e.Student | None:
        return self.out(m.Student.objects.filter(application_id=application).first())

    def counted(self, place: UUID) -> int:
        return m.Student.objects.filter(container_id=place).count()

    def of_person(self, person: UUID, place: UUID | None = None) -> list[e.Student]:
        rows = m.Student.objects.filter(person_id=person)
        if place is not None:
            rows = rows.filter(container_id=place)
        return self.all(rows.order_by("name", "id"))


class Guardians(_Rows):
    def of(self, student: UUID) -> list[e.Guardian]:
        return self.all(m.Guardian.objects.filter(student_id=student).order_by("-primary", "position", "id"))

    def of_person(self, person: UUID) -> list[e.Guardian]:
        return self.all(m.Guardian.objects.filter(person_id=person).order_by("id"))


class Enrolments(_Rows):
    def of(self, student: UUID) -> list[e.Enrolment]:
        return self.all(m.Enrolment.objects.filter(student_id=student).order_by("started_on", "id"))

    def live(self, student: UUID, programme: UUID) -> e.Enrolment | None:
        return self.out(m.Enrolment.objects.filter(student_id=student, programme_id=programme,
                                                   status__in=[e.ACTIVE, e.SUSPENDED]).first())


class Placements(_Rows):
    def of_student(self, student: UUID) -> list[e.Placement]:
        return self.all(m.Placement.objects.filter(student_id=student).order_by("placed_on", "id"))

    def sitting(self, student: UUID, period: UUID) -> e.Placement | None:
        return self.out(m.Placement.objects.filter(student_id=student, period_id=period, status=e.SITTING).first())

    def in_class(self, class_id: UUID, *, sitting_only: bool = True) -> list[e.Placement]:
        rows = m.Placement.objects.filter(class_id=class_id)
        if sitting_only:
            rows = rows.filter(status=e.SITTING)
        return self.all(rows.order_by("id"))

    def counted(self, *, class_id: UUID | None = None, period: UUID | None = None) -> int:
        rows = m.Placement.objects.filter(status=e.SITTING)
        if class_id is not None:
            rows = rows.filter(class_id=class_id)
        if period is not None:
            rows = rows.filter(period_id=period)
        return rows.count()


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.students = Students(m.Student, e.Student)
        self.guardians = Guardians(m.Guardian, e.Guardian)
        self.enrolments = Enrolments(m.Enrolment, e.Enrolment)
        self.placements = Placements(m.Placement, e.Placement)
