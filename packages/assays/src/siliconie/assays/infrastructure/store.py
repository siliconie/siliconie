"""Assays' records in Django."""
from __future__ import annotations

from dataclasses import fields
from typing import Any
from uuid import UUID

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


def _out(row: Any) -> e.Assay | None:
    return e.Assay(**{f.name: getattr(row, f.name) for f in fields(e.Assay)}) if row is not None else None


def _values(item: e.Assay) -> dict[str, Any]:
    return {f.name: getattr(item, f.name) for f in fields(item)}


class Assays:
    def get(self, key: UUID) -> e.Assay | None:
        return _out(m.Assay.objects.filter(id=key).first())

    def locked(self, key: UUID) -> e.Assay | None:
        return _out(m.Assay.objects.select_for_update().filter(id=key).first())

    def add(self, item: e.Assay) -> None:
        m.Assay.objects.create(**_values(item))

    def save(self, item: e.Assay) -> None:
        values = _values(item)
        values.pop("id")
        m.Assay.objects.filter(id=item.id).update(**values)

    def of(self, place: UUID, *, subject_type: str = "", subject: UUID | None = None) -> list[e.Assay]:
        rows = m.Assay.objects.filter(container_id=place)
        if subject_type:
            rows = rows.filter(subject_type=subject_type)
        if subject is not None:
            rows = rows.filter(subject_id=subject)
        return [_out(x) for x in rows.order_by("-created_at", "id")[:500]]


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.assays = Assays()
