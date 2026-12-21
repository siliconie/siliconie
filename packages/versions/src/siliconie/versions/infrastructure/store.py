"""Versions' records in Django."""
from __future__ import annotations

from dataclasses import fields
from functools import reduce
from operator import or_
from typing import Any
from uuid import UUID

from django.db.models import Q

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from ..domain.entities import Entries, Entry
from ..domain.tree import apply, difference, worth_a_snapshot
from . import models as m


class _Table:
    """Records of one entity, field for field."""

    model: Any
    entity: Any

    def __init_subclass__(cls) -> None:
        cls.names = [f.name for f in fields(cls.entity)]

    def _read(self, r: Any) -> Any:
        return self.entity(**{k: getattr(r, k) for k in self.names}) if r is not None else None

    def _row(self, item: Any) -> Any:
        return self.model(**{k: getattr(item, k) for k in self.names})

    def _page(self, rows: Any, after: str | None, limit: int) -> list[Any]:
        if after:
            rows = rows.filter(id__gt=after)
        return [self._read(r) for r in rows.order_by("id")[:limit]]

    def get(self, key: UUID, *, lock: bool = False) -> Any:
        rows = self.model.objects.select_for_update() if lock else self.model.objects
        return self._read(rows.filter(id=key).first())

    def add(self, item: Any) -> None:
        self._row(item).save(force_insert=True)

    def save(self, item: Any) -> None:
        self.model.objects.filter(id=item.id).update(**{k: getattr(item, k) for k in self.names if k != "id"})

    def remove(self, key: UUID) -> None:
        self.model.objects.filter(id=key).delete()


class Repositories(_Table):
    model, entity = m.Repository, e.Repository

    def about(self, place: UUID, subject_type: str, subject_id: str) -> list[e.Repository]:
        rows = self.model.objects.filter(container_id=place, subject_type=subject_type, subject_id=subject_id)
        return [self._read(r) for r in rows.order_by("id")]

    def page(self, place: UUID, kinds: list[str], status: str, after: str | None, limit: int) -> list[e.Repository]:
        rows = self.model.objects.filter(container_id=place, kind__in=kinds)
        return self._page(rows.filter(status=status) if status else rows, after, limit)

    def remove(self, key: UUID) -> None:
        for model in (m.Edition, m.Revision, m.Content, m.Item, m.Branch):
            model.objects.filter(repository_id=key).delete()
        super().remove(key)


class Branches(_Table):
    model, entity = m.Branch, e.Branch

    def named(self, repository_id: UUID, name: str) -> e.Branch | None:
        return self._read(self.model.objects.filter(repository_id=repository_id, name__iexact=name,
                                                    status=e.OPEN).first())

    def page(self, repository_id: UUID, status: str, after: str | None, limit: int) -> list[e.Branch]:
        rows = self.model.objects.filter(repository_id=repository_id)
        return self._page(rows.filter(status=status) if status else rows, after, limit)

    def count_open(self, repository_id: UUID) -> int:
        return self.model.objects.filter(repository_id=repository_id, status=e.OPEN).count()


class Items:
    def types(self, repository_id: UUID, ids: list[UUID]) -> dict[UUID, str]:
        return dict(m.Item.objects.filter(repository_id=repository_id, id__in=ids).values_list("id", "type"))

    def repositories_of(self, ids: list[UUID]) -> dict[UUID, UUID]:
        return dict(m.Item.objects.filter(id__in=ids).values_list("id", "repository_id")) if ids else {}

    def add(self, items: list[e.Item]) -> None:
        m.Item.objects.bulk_create([m.Item(id=x.id, repository_id=x.repository_id, type=x.type) for x in items],
                                   batch_size=500)


class Contents(_Table):
    model, entity = m.Content, e.Content

    def many(self, ids: list[UUID]) -> dict[UUID, e.Content]:
        return {r.id: self._read(r) for r in self.model.objects.filter(id__in=ids)}

    def owners(self, ids: list[UUID]) -> dict[UUID, UUID]:
        return dict(self.model.objects.filter(id__in=ids).values_list("id", "item_id"))

    def titles(self, ids: list[UUID]) -> dict[UUID, str]:
        return dict(self.model.objects.filter(id__in=ids).values_list("id", "title"))

    def same(self, pairs: list[tuple[UUID, str]]) -> dict[tuple[UUID, str], UUID]:
        wanted = set(pairs)
        rows = self.model.objects.filter(item_id__in=[i for i, _ in pairs], hash__in=[h for _, h in pairs])
        return {(i, h): key for i, h, key in rows.values_list("item_id", "hash", "id") if (i, h) in wanted}

    def add(self, items: list[e.Content]) -> None:
        self.model.objects.bulk_create([self._row(x) for x in items], batch_size=200)

    def files(self, repository_id: UUID) -> set[str]:
        rows = self.model.objects.filter(repository_id=repository_id).exclude(files=[])
        return {f for held in rows.values_list("files", flat=True) for f in held}

    def using(self, file_id: str) -> bool:
        return self.model.objects.filter(files__contains=[file_id]).exists()


def _kept(x: Entry | None) -> list[Any] | None:
    return None if x is None else [str(x.content), str(x.parent) if x.parent else None, x.rank]


def _entries(kept: dict[str, Any]) -> dict[UUID, Entry | None]:
    return {UUID(i): None if x is None else Entry(UUID(x[0]), UUID(x[1]) if x[1] else None, x[2])
            for i, x in kept.items()}


class Revisions(_Table):
    model, entity = m.Revision, e.Revision

    def get(self, key: UUID, *, lock: bool = False) -> e.Revision | None:
        return self._read(self.model.objects.filter(id=key).defer("entries").first())

    def _tree(self, key: UUID) -> tuple[UUID, Entries, Entries]:
        """The snapshot's id, its tree, and the revision's tree."""
        kept, snapshot_id = self.model.objects.values_list("entries", "snapshot_id").get(id=key)
        if snapshot_id is None:
            whole: Any = _entries(kept)
            return key, whole, whole
        snapshot: Any = _entries(self.model.objects.values_list("entries", flat=True).get(id=snapshot_id))
        return snapshot_id, snapshot, apply(snapshot, _entries(kept))

    def entries(self, key: UUID) -> Entries:
        return self._tree(key)[2]

    def add(self, item: e.Revision, entries: Entries) -> None:
        row = self._row(item)
        kept: Any = entries
        if item.parent_id is not None:
            snapshot_id, snapshot, _ = self._tree(item.parent_id)
            changes = difference(snapshot, entries)
            if not worth_a_snapshot(len(changes), len(entries)):
                row.snapshot_id, kept = snapshot_id, changes
        row.entries = {str(i): _kept(x) for i, x in kept.items()}
        row.save(force_insert=True)

    def graph(self, repository_id: UUID, upto: int, limit: int) -> list[tuple[UUID, int, UUID | None, UUID | None]]:
        rows = self.model.objects.filter(repository_id=repository_id, number__lte=upto).order_by("-number")
        return list(rows.values_list("id", "number", "parent_id", "merged_id")[:limit])

    def history(self, repository_id: UUID, reach: list[tuple[UUID, int]], item: UUID | None, before: int | None,
                limit: int) -> list[e.Revision]:
        on = reduce(or_, (Q(branch_id=branch, number__lte=number) for branch, number in reach))
        rows = self.model.objects.filter(on, repository_id=repository_id).defer("entries")
        if item is not None:
            rows = rows.filter(changed__has_key=str(item))
        if before is not None:
            rows = rows.filter(number__lt=before)
        return [self._read(r) for r in rows.order_by("-number")[:limit]]


class Editions(_Table):
    model, entity = m.Edition, e.Edition

    def named(self, repository_id: UUID, name: str) -> e.Edition | None:
        return self._read(self.model.objects.filter(repository_id=repository_id, name__iexact=name).first())

    def page(self, repository_id: UUID, after: str | None, limit: int) -> list[e.Edition]:
        return self._page(self.model.objects.filter(repository_id=repository_id), after, limit)


class People:
    def saved(self, person: UUID) -> list[e.Revision]:
        rows = m.Revision.objects.filter(created_by=person).defer("entries", "changed").order_by("id")
        return [e.Revision(id=r.id, repository_id=r.repository_id, branch_id=r.branch_id, number=r.number, how=r.how,
                           message=r.message, created_at=r.created_at) for r in rows]

    def forget(self, person: UUID) -> int:
        return sum(model.objects.filter(created_by=person).update(created_by=None)
                   for model in (m.Repository, m.Branch, m.Revision, m.Edition))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.repositories = Repositories()
        self.branches = Branches()
        self.items = Items()
        self.contents = Contents()
        self.revisions = Revisions()
        self.editions = Editions()
        self.people = People()
