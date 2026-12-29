"""Templates' records in Django."""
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

    def add(self, item: Any) -> None:
        self.model.objects.create(**self.values(item))


class Templates(_Rows):
    def get(self, template_id: UUID) -> e.Template | None:
        return self.out(m.Template.objects.filter(id=template_id).first())

    def locked(self, template_id: UUID) -> e.Template | None:
        return self.out(m.Template.objects.select_for_update().filter(id=template_id).first())

    def page(self, after: str | None, limit: int, *, place: UUID | None = None, shared_with: UUID | None = None,
             kinds: Collection[str] = (), statuses: Collection[str] = (), tag: str = "",
             words: str = "", hidden: bool | None = None) -> list[e.Template]:
        rows = m.Template.objects.all()
        if place is not None:
            rows = rows.filter(container_id=place)
        if shared_with is not None:
            rows = rows.filter(Q(visibility=e.EVERYONE) | Q(container_id=shared_with))
        if kinds:
            rows = rows.filter(kind__in=list(kinds))
        if statuses:
            rows = rows.filter(status__in=list(statuses))
        if hidden is not None:
            rows = rows.filter(hidden_at__isnull=not hidden)
        if tag:
            rows = rows.filter(tags__contains=[tag])
        for word in words.split()[:5]:
            rows = rows.filter(Q(name__icontains=word) | Q(summary__icontains=word))
        if after:
            rows = rows.filter(id__lt=after)
        return self.all(rows.order_by("-id")[:limit])

    def save(self, x: e.Template) -> None:
        values = self.values(x)
        values.pop("id")
        m.Template.objects.filter(id=x.id).update(**values)

    def remove(self, template_id: UUID) -> None:
        m.Template.objects.filter(id=template_id).delete()

    def everywhere(self, person: UUID) -> list[e.Template]:
        return self.all(m.Template.objects.filter(created_by=person).order_by("id"))


class Versions(_Rows):
    def get(self, template_id: UUID, number: int) -> e.Version | None:
        return self.out(m.Version.objects.filter(template_id=template_id, number=number).first())

    def of(self, template_id: UUID) -> list[e.Version]:
        return self.all(m.Version.objects.filter(template_id=template_id).order_by("-number"))


class Mades(_Rows):
    def page(self, place: UUID, after: str | None, limit: int) -> list[e.Made]:
        rows = m.Made.objects.filter(container_id=place)
        if after:
            rows = rows.filter(id__lt=after)
        return self.all(rows.order_by("-id")[:limit])


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.templates = Templates(m.Template, e.Template)
        self.versions = Versions(m.Version, e.Version)
        self.made = Mades(m.Made, e.Made)
