"""Admissions' records in Django."""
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


class Intakes(_Rows):
    def of(self, place: UUID, *, statuses: Collection[str] = ()) -> list[e.Intake]:
        rows = m.Intake.objects.filter(container_id=place)
        if statuses:
            rows = rows.filter(status__in=list(statuses))
        return self.all(rows.order_by("-created_at", "-id"))


class Applications(_Rows):
    def page(self, place: UUID, after: str | None, limit: int, *, intake: UUID | None = None,
             statuses: Collection[str] = (), words: str = "") -> list[e.Application]:
        rows = m.Application.objects.filter(container_id=place)
        if intake is not None:
            rows = rows.filter(intake_id=intake)
        if statuses:
            rows = rows.filter(status__in=list(statuses))
        for word in words.split()[:5]:
            rows = rows.filter(Q(name__icontains=word) | Q(number__icontains=word) | Q(email__icontains=word) | Q(
                phone__icontains=word) | Q(guardian_name__icontains=word) | Q(guardian_phone__icontains=word))
        if after:
            rows = rows.filter(id__lt=after)
        return self.all(rows.order_by("-id")[:limit])

    def of_intake(self, intake: UUID) -> list[e.Application]:
        return self.all(m.Application.objects.filter(intake_id=intake).order_by("number"))

    def counted(self, intake: UUID, statuses: Collection[str] = ()) -> int:
        rows = m.Application.objects.filter(intake_id=intake)
        if statuses:
            rows = rows.filter(status__in=list(statuses))
        return rows.count()

    def in_place(self, place: UUID) -> int:
        return m.Application.objects.filter(container_id=place).count()

    def sent_by(self, person: UUID, place: UUID | None = None) -> list[e.Application]:
        rows = m.Application.objects.filter(applied_by=person)
        if place is not None:
            rows = rows.filter(container_id=place)
        return self.all(rows.order_by("-submitted_at", "-id"))

    def about(self, person: UUID) -> list[e.Application]:
        return self.all(m.Application.objects.filter(person_id=person).order_by("-submitted_at", "-id"))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.intakes = Intakes(m.Intake, e.Intake)
        self.applications = Applications(m.Application, e.Application, {"intake_id": "intake_id"})
