"""The Django store: storage's repository on its own table. Records cross into the application as the domain's
dataclasses, whose field names are the model's column names."""
from __future__ import annotations

from dataclasses import fields
from typing import Any
from uuid import UUID

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


class Files:
    @staticmethod
    def _record(row: m.File) -> e.File:
        return e.File(**{f.name: getattr(row, f.name) for f in fields(e.File)})

    @staticmethod
    def _values(f: e.File) -> dict[str, Any]:
        return {x.name: getattr(f, x.name) for x in fields(f) if x.name != "id"}

    def add(self, f: e.File) -> None:
        m.File.objects.create(id=f.id, **self._values(f))

    def get(self, file_id: UUID) -> e.File | None:
        row = m.File.objects.filter(id=file_id).first()
        return None if row is None else self._record(row)

    def save(self, f: e.File) -> None:
        m.File.objects.filter(id=f.id).update(**self._values(f))

    def remove(self, file_id: UUID) -> None:
        m.File.objects.filter(id=file_id).delete()

    def page(self, container_id: UUID, before: str | None, limit: int, *, created_by: UUID | None = None,
             purpose: str | None = None) -> list[e.File]:
        rows = m.File.objects.filter(container_id=container_id, status=e.READY)
        if created_by is not None:
            rows = rows.filter(created_by=created_by)
        if purpose is not None:
            rows = rows.filter(purpose=purpose)
        if before:
            rows = rows.filter(id__lt=before)
        return [self._record(r) for r in rows.order_by("-id")[:limit]]

    def of_person(self, person_id: UUID, limit: int = 10000) -> list[e.File]:
        return [self._record(r) for r in m.File.objects.filter(created_by=person_id).order_by("id")[:limit]]

    def forget_person(self, person_id: UUID) -> int:
        return m.File.objects.filter(created_by=person_id).update(created_by=None)


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.files = Files()
