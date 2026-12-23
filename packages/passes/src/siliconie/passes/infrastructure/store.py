"""Passes' records in Django."""
from __future__ import annotations

from collections.abc import Collection
from dataclasses import fields
from typing import Any
from uuid import UUID

from django.db.models import Count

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

    def locked(self, key: UUID) -> Any:
        return self.out(self.model.objects.select_for_update().filter(id=key).first())

    def add(self, item: Any) -> None:
        self.model.objects.create(**self.values(item))

    def save(self, item: Any) -> None:
        values = self.values(item)
        values.pop("id")
        self.model.objects.filter(id=item.id).update(**values)


class Passes(_Rows):
    def by_code(self, place: UUID, code: str, *, lock: bool = False) -> e.Pass | None:
        rows = m.Pass.objects.select_for_update() if lock else m.Pass.objects
        return self.out(rows.filter(container_id=place, code=code).first()) if code else None

    def code_taken(self, code: str) -> bool:
        return m.Pass.objects.filter(code=code).exists()

    def page(self, place: UUID, after: str | None, limit: int, *, subject_kind: str = "",
             subject_id: UUID | None = None, person: UUID | None = None, statuses: Collection[str] = ()) -> list[e.Pass]:
        rows = m.Pass.objects.filter(container_id=place)
        if subject_kind:
            rows = rows.filter(subject_kind=subject_kind)
        if subject_id is not None:
            rows = rows.filter(subject_id=subject_id)
        if person is not None:
            rows = rows.filter(person_id=person)
        if statuses:
            rows = rows.filter(status__in=list(statuses))
        if after:
            rows = rows.filter(id__lt=after)
        return self.all(rows.order_by("-id")[:limit])

    def of_subject(self, subject_kind: str, subject_id: UUID) -> list[e.Pass]:
        return self.all(m.Pass.objects.filter(subject_kind=subject_kind, subject_id=subject_id).order_by("id"))

    def counts(self, place: UUID, subject_kind: str, subject_id: UUID) -> dict[str, int]:
        rows = m.Pass.objects.filter(container_id=place, subject_kind=subject_kind, subject_id=subject_id)
        return {r["status"]: r["n"] for r in rows.values("status").annotate(n=Count("id"))}

    def everywhere(self, person: UUID) -> list[e.Pass]:
        return self.all(m.Pass.objects.filter(person_id=person).order_by("id"))


class Scans(_Rows):
    def page(self, place: UUID, after: str | None, limit: int, *, pass_id: UUID | None = None,
             gate: str = "") -> list[e.Scan]:
        rows = m.Scan.objects.filter(container_id=place)
        if pass_id is not None:
            rows = rows.filter(pass_id=pass_id)
        if gate:
            rows = rows.filter(gate=gate)
        if after:
            rows = rows.filter(id__lt=after)
        return self.all(rows.order_by("-id")[:limit])


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.passes = Passes(m.Pass, e.Pass)
        self.scans = Scans(m.Scan, e.Scan)
