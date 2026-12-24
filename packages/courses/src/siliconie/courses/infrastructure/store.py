"""Courses' records in Django."""
from __future__ import annotations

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


class Courses(_Rows):
    def of(self, place: UUID, *, status: str = "") -> list[e.Course]:
        rows = m.Course.objects.filter(container_id=place)
        if status:
            rows = rows.filter(status=status)
        return self.all(rows.order_by("title", "id"))


class Units(_Rows):
    def of(self, course: UUID) -> list[e.Unit]:
        return self.all(m.Unit.objects.filter(course_id=course).order_by("position", "id"))


class Lessons(_Rows):
    def of(self, course: UUID) -> list[e.Lesson]:
        return self.all(m.Lesson.objects.filter(course_id=course).order_by("position", "id"))

    def with_quiz(self, quiz: UUID) -> list[e.Lesson]:
        return self.all(m.Lesson.objects.filter(quiz_id=quiz))


class Learners(_Rows):
    def find(self, course: UUID, person: UUID) -> e.Learner | None:
        return self.out(m.Learner.objects.filter(course_id=course, person_id=person).first())

    def of(self, course: UUID) -> list[e.Learner]:
        return self.all(m.Learner.objects.filter(course_id=course).order_by("started_at", "id"))

    def of_person(self, place: UUID, person: UUID) -> list[e.Learner]:
        return self.all(m.Learner.objects.filter(container_id=place, person_id=person).order_by("-started_at"))


class Done(_Rows):
    def of(self, learner: UUID) -> list[e.Done]:
        return self.all(m.Done.objects.filter(learner_id=learner))

    def has(self, learner: UUID, lesson: UUID) -> bool:
        return m.Done.objects.filter(learner_id=learner, lesson_id=lesson).exists()


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.courses = Courses(m.Course, e.Course)
        self.units = Units(m.Unit, e.Unit)
        self.lessons = Lessons(m.Lesson, e.Lesson)
        self.learners = Learners(m.Learner, e.Learner)
        self.done = Done(m.Done, e.Done)
