"""Quizzes' records in Django."""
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



class Quizzes(_Rows):
    def of(self, place: UUID, *, status: str = "") -> list[e.Quiz]:
        rows = m.Quiz.objects.filter(container_id=place)
        if status:
            rows = rows.filter(status=status)
        return self.all(rows.order_by("-created_at", "id"))

    def using_pool(self, pool: UUID) -> bool:
        return m.Quiz.objects.filter(pool_id=pool).exists()

    def using_question(self, question: str) -> bool:
        return m.Quiz.objects.filter(items__contains=[{"question": question}]).exists()


class Attempts(_Rows):
    def of_quiz(self, quiz: UUID) -> list[e.Attempt]:
        return self.all(m.Attempt.objects.filter(quiz_id=quiz).order_by("started_at", "id"))

    def of_person(self, quiz: UUID, person: UUID) -> list[e.Attempt]:
        return self.all(m.Attempt.objects.filter(quiz_id=quiz, person_id=person).order_by("number"))

    def of_person_here(self, place: UUID, person: UUID) -> list[e.Attempt]:
        return self.all(m.Attempt.objects.filter(container_id=place, person_id=person).order_by("-started_at"))

    def asked(self, question: str) -> bool:
        return m.Attempt.objects.filter(questions__contains=[{"question": question}]).exists()


class Responses(_Rows):
    def of(self, attempt: UUID) -> list[e.Response]:
        return self.all(m.Response.objects.filter(attempt_id=attempt).order_by("id"))

    def of_attempts(self, attempts: list[UUID]) -> list[e.Response]:
        return self.all(m.Response.objects.filter(attempt_id__in=attempts))

    def find(self, attempt: UUID, question: UUID) -> e.Response | None:
        return self.out(m.Response.objects.filter(attempt_id=attempt, question_id=question).first())

    def waiting(self, quiz: UUID) -> list[e.Response]:
        return self.all(m.Response.objects.filter(attempt__quiz_id=quiz, needs_marking=True).order_by("at", "id"))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.quizzes = Quizzes(m.Quiz, e.Quiz)
        self.attempts = Attempts(m.Attempt, e.Attempt)
        self.responses = Responses(m.Response, e.Response)
