"""Media's records in Django."""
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


class Folders(_Rows):
    def of(self, place: UUID) -> list[e.Folder]:
        return self.all(m.Folder.objects.filter(container_id=place).order_by("name", "id"))

    def has_anything(self, folder_id: UUID) -> bool:
        return m.Folder.objects.filter(parent_id=folder_id).exists() or m.Asset.objects.filter(
            folder_id=folder_id).exists()


class Assets(_Rows):
    def many(self, ids: Collection[UUID]) -> list[e.Asset]:
        return self.all(m.Asset.objects.filter(id__in=list(ids)))

    def by_file(self, place: UUID, file_id: UUID) -> e.Asset | None:
        return self.out(m.Asset.objects.filter(container_id=place, file_id=file_id).first())

    def page(self, place: UUID, after: str | None, limit: int, *, folder: UUID | None = None, top: bool = False,
             kind: str = "", tag: str = "", words: str = "", unused: bool = False) -> list[e.Asset]:
        rows = m.Asset.objects.filter(container_id=place)
        if folder is not None:
            rows = rows.filter(folder_id=folder)
        elif top:
            rows = rows.filter(folder_id=None)
        if kind:
            rows = rows.filter(kind=kind)
        if tag:
            rows = rows.filter(tags__contains=[tag])
        for word in words.split()[:5]:
            rows = rows.filter(Q(name__icontains=word) | Q(alt__icontains=word) | Q(caption__icontains=word))
        if unused:
            rows = rows.exclude(id__in=m.Use.objects.values("asset_id"))
        if after:
            rows = rows.filter(id__lt=after)
        return self.all(rows.order_by("-id")[:limit])

    def everywhere(self, person: UUID) -> list[e.Asset]:
        return self.all(m.Asset.objects.filter(uploaded_by=person).order_by("id"))


class Uses(_Rows):
    def of(self, asset_id: UUID) -> list[e.Use]:
        return self.all(m.Use.objects.filter(asset_id=asset_id).order_by("kind", "label"))

    def find(self, asset_id: UUID, kind: str, thing: UUID) -> e.Use | None:
        return self.out(m.Use.objects.filter(asset_id=asset_id, kind=kind, thing=thing).first())

    def drop(self, kind: str, thing: UUID, asset_id: UUID | None = None) -> int:
        rows = m.Use.objects.filter(kind=kind, thing=thing)
        if asset_id is not None:
            rows = rows.filter(asset_id=asset_id)
        return rows.delete()[0]


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.folders = Folders(m.Folder, e.Folder)
        self.assets = Assets(m.Asset, e.Asset)
        self.uses = Uses(m.Use, e.Use)
