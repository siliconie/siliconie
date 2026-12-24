"""Questions' records in Django."""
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

    def add(self, item: Any) -> None:
        self.model.objects.create(**self.values(item))

    def save(self, item: Any) -> None:
        values = self.values(item)
        values.pop("id")
        self.model.objects.filter(id=item.id).update(**values)

    def remove(self, key: UUID) -> None:
        self.model.objects.filter(id=key).delete()


class Questions(_Rows):
    def many(self, keys: Collection[UUID]) -> list[e.Question]:
        return self.all(m.Question.objects.filter(id__in=list(keys)))

    def of(self, place: UUID, *, q: str = "", kind: str = "", tag: str = "", difficulty: int | None = None,
           status: str = "active", limit: int = 50, offset: int = 0) -> tuple[list[e.Question], int]:
        rows = m.Question.objects.filter(container_id=place)
        if status:
            rows = rows.filter(status=status)
        if kind:
            rows = rows.filter(kind=kind)
        if difficulty:
            rows = rows.filter(difficulty=difficulty)
        if q:
            rows = rows.filter(Q(prompt__icontains=q) | Q(explanation__icontains=q))
        found = list(rows.order_by("-changed_at", "id"))
        if tag:
            found = [r for r in found if tag.casefold() in r.tags]
        return self.all(found[offset:offset + limit]), len(found)

    def matching(self, place: UUID, *, tags: list[str], kinds: list[str], lowest: int,
                 highest: int) -> list[e.Question]:
        rows = m.Question.objects.filter(container_id=place, status=e.ACTIVE, difficulty__gte=lowest,
                                         difficulty__lte=highest)
        if kinds:
            rows = rows.filter(kind__in=kinds)
        found = list(rows)
        if tags:
            found = [r for r in found if set(tags) & set(r.tags)]
        return self.all(found)


class Pools(_Rows):
    def of(self, place: UUID) -> list[e.Pool]:
        return self.all(m.Pool.objects.filter(container_id=place).order_by("name", "id"))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.questions = Questions(m.Question, e.Question)
        self.pools = Pools(m.Pool, e.Pool)
