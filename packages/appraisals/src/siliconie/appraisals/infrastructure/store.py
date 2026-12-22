"""Appraisals' records in Django."""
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
    def __init__(self, model: Any, entity: Any, keys: dict[str, str] | None = None) -> None:
        self.model, self.entity = model, entity
        self.names = [f.name for f in fields(entity)]
        self.keys = keys or {}

    def out(self, row: Any) -> Any:
        return self.entity(**{k: getattr(row, self.keys.get(k, k)) for k in self.names}) if row is not None else None

    def all(self, rows: Any) -> list[Any]:
        return [self.out(r) for r in rows]

    def values(self, item: Any) -> dict[str, Any]:
        return {self.keys.get(k, k): getattr(item, k) for k in self.names}

    def get(self, key: UUID) -> Any:
        return self.out(self.model.objects.filter(id=key).first())

    def locked(self, key: UUID) -> Any:
        return self.out(self.model.objects.select_for_update().filter(id=key).first())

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


def _paged(rows: Any, after: str | None, limit: int) -> Any:
    if after:
        rows = rows.filter(id__lt=after)
    return rows.order_by("-id")[:limit]


class Cycles(_Rows):
    def page(self, place: UUID, after: str | None, limit: int, *, status: str = "") -> list[e.Cycle]:
        rows = m.Cycle.objects.filter(container_id=place)
        if status:
            rows = rows.filter(status=status)
        return self.all(_paged(rows, after, limit))


class Reviews(_Rows):
    def of_cycle(self, cycle_id: UUID, *, person: UUID | None = None, kind: str = "", status: str = "",
                 reviewer: UUID | None = None) -> list[e.Review]:
        rows = m.Review.objects.filter(cycle_id=cycle_id)
        if person is not None:
            rows = rows.filter(person_id=person)
        if kind:
            rows = rows.filter(kind=kind)
        if status:
            rows = rows.filter(status=status)
        if reviewer is not None:
            rows = rows.filter(reviewer_id=reviewer)
        return self.all(rows.order_by("person_id", "kind", "id")[:5000])

    def to_write(self, place: UUID, reviewer: UUID) -> list[e.Review]:
        rows = m.Review.objects.filter(container_id=place, reviewer_id=reviewer, status=e.PENDING,
                                       cycle__status=e.OPEN)
        return self.all(rows.order_by("id")[:500])

    def about(self, place: UUID, person: UUID) -> list[e.Review]:
        return self.all(m.Review.objects.filter(container_id=place, person_id=person).order_by("-id")[:500])

    def everywhere(self, person: UUID) -> list[e.Review]:
        rows = m.Review.objects.filter(Q(person_id=person) | Q(reviewer_id=person))
        return self.all(rows.order_by("id"))


class Feedbacks(_Rows):
    def page(self, place: UUID, after: str | None, limit: int, *, to: UUID | None = None,
             given_by: UUID | None = None, people: list[UUID] | None = None) -> list[e.Feedback]:
        rows = m.Feedback.objects.filter(container_id=place)
        if to is not None:
            rows = rows.filter(to_id=to)
        if given_by is not None:
            rows = rows.filter(from_id=given_by)
        if people is not None:
            rows = rows.filter(to_id__in=people, to_manager=True)
        return self.all(_paged(rows, after, limit))

    def everywhere(self, person: UUID) -> list[e.Feedback]:
        return self.all(m.Feedback.objects.filter(Q(to_id=person) | Q(from_id=person)).order_by("id"))


class Plans(_Rows):
    def page(self, place: UUID, after: str | None, limit: int, *, person: UUID | None = None,
             manager: UUID | None = None, status: str = "") -> list[e.Plan]:
        rows = m.Plan.objects.filter(container_id=place)
        if person is not None:
            rows = rows.filter(person_id=person)
        if manager is not None:
            rows = rows.filter(manager_id=manager)
        if status:
            rows = rows.filter(status=status)
        return self.all(_paged(rows, after, limit))

    def open_for(self, place: UUID, person: UUID) -> e.Plan | None:
        return self.out(m.Plan.objects.filter(container_id=place, person_id=person, status=e.ACTIVE).first())

    def everywhere(self, person: UUID) -> list[e.Plan]:
        return self.all(m.Plan.objects.filter(person_id=person).order_by("id"))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.cycles = Cycles(m.Cycle, e.Cycle)
        self.reviews = Reviews(m.Review, e.Review)
        self.feedbacks = Feedbacks(m.Feedback, e.Feedback)
        self.plans = Plans(m.Plan, e.Plan)
