"""Gradebook's records in Django."""
from __future__ import annotations

from collections.abc import Collection
from dataclasses import fields
from typing import Any
from uuid import UUID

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

    def add(self, item: Any) -> None:
        self.model.objects.create(**self.values(item))

    def save(self, item: Any) -> None:
        values = self.values(item)
        values.pop("id")
        self.model.objects.filter(id=item.id).update(**values)

    def remove(self, key: UUID) -> None:
        self.model.objects.filter(id=key).delete()


class Scales(_Rows):
    def of(self, place: UUID) -> list[e.Scale]:
        return self.all(m.Scale.objects.filter(container_id=place).order_by("-default", "name", "id"))


class Assessments(_Rows):
    def of_class(self, class_id: UUID, *, subject: UUID | None = None, period: UUID | None = None,
                 published: bool = False) -> list[e.Assessment]:
        rows = m.Assessment.objects.filter(class_id=class_id)
        if subject is not None:
            rows = rows.filter(subject_id=subject)
        if period is not None:
            rows = rows.filter(period_id=period)
        if published:
            rows = rows.filter(status=e.PUBLISHED)
        return self.all(rows.order_by("held_on", "created_at", "id"))

    def using_subject(self, subject: UUID) -> bool:
        return m.Assessment.objects.filter(subject_id=subject).exists()

    def using_class(self, class_id: UUID) -> bool:
        return m.Assessment.objects.filter(class_id=class_id).exists()


class Scores(_Rows):
    def of(self, assessment: UUID) -> list[e.Score]:
        return self.all(m.Score.objects.filter(assessment_id=assessment).order_by("id"))

    def of_assessments(self, assessments: Collection[UUID]) -> list[e.Score]:
        return self.all(m.Score.objects.filter(assessment_id__in=list(assessments)))

    def find(self, assessment: UUID, student: UUID) -> e.Score | None:
        return self.out(m.Score.objects.filter(assessment_id=assessment, student_id=student).first())


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.scales = Scales(m.Scale, e.Scale)
        self.assessments = Assessments(m.Assessment, e.Assessment)
        self.scores = Scores(m.Score, e.Score)
