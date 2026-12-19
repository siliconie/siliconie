"""Credentials' records in Django."""
from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import fields
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


class _Rows:
    """One table, read and written as one of the domain's dataclasses."""

    def __init__(self, model: Any, entity: Any) -> None:
        self.model, self.entity = model, entity
        self.names = [f.name for f in fields(entity)]

    def out(self, row: Any) -> Any:
        return self.entity(**{k: getattr(row, k) for k in self.names}) if row is not None else None

    def all(self, rows: Any) -> list[Any]:
        return [self.out(r) for r in rows]

    def page(self, rows: Any, after: str | None, limit: int) -> list[Any]:
        return self.all((rows.filter(id__gt=after) if after else rows).order_by("id")[:limit])

    def get(self, key: UUID) -> Any:
        return self.out(self.model.objects.filter(id=key).first())

    def locked(self, key: UUID) -> Any:
        return self.out(self.model.objects.select_for_update().filter(id=key).first())

    def add(self, item: Any) -> None:
        self.model.objects.create(**{k: getattr(item, k) for k in self.names})

    def save(self, item: Any) -> None:
        self.model.objects.filter(id=item.id).update(**{k: getattr(item, k) for k in self.names if k != "id"})


class Kinds(_Rows):
    def of(self, places: Sequence[UUID]) -> list[e.Kind]:
        return self.all(m.Kind.objects.filter(container_id__in=places).order_by("title", "id"))


class Records(_Rows):
    def many(self, ids: Collection[UUID]) -> list[e.Record]:
        return self.all(m.Record.objects.filter(id__in=ids).order_by("id"))

    def kept_by(self, place: UUID, after: str | None, limit: int, *, person: UUID | None = None,
                kind: UUID | None = None, until: date | None = None) -> list[e.Record]:
        rows = m.Record.objects.filter(container_id=place, own=False)
        if person is not None:
            rows = rows.filter(person_id=person)
        if kind is not None:
            rows = rows.filter(kind_id=kind)
        if until is not None:
            rows = rows.filter(status=e.ACTIVE, expires_on__lte=until)
        return self.page(rows, after, limit)

    def own_of(self, person: UUID, after: str | None, limit: int) -> list[e.Record]:
        return self.page(m.Record.objects.filter(person_id=person, own=True), after, limit)

    def held(self, place: UUID | None, person: UUID | None, kinds: Collection[UUID]) -> list[e.Record]:
        rows = m.Record.objects.filter(status=e.ACTIVE, person_id=person, kind_id__in=kinds, own=place is None)
        return self.all((rows if place is None else rows.filter(container_id=place)).order_by("id"))

    def about(self, person: UUID) -> list[e.Record]:
        return self.all(m.Record.objects.filter(person_id=person).order_by("id"))

    def replacement(self, record_id: UUID) -> e.Record | None:
        return self.out(m.Record.objects.filter(replaces_id=record_id, status=e.ACTIVE).first())

    def uses_file(self, file_id: UUID) -> bool:
        return m.Record.objects.filter(file_id=file_id).exists()

    def remove(self, record_id: UUID) -> None:
        m.Record.objects.filter(id=record_id).delete()


class Shares(_Rows):
    def of(self, record_id: UUID) -> list[e.Share]:
        return self.all(m.Share.objects.filter(record_id=record_id).order_by("id"))

    def live(self, record_id: UUID, place: UUID, owner: str = "", subject_id: str = "") -> e.Share | None:
        return self.out(m.Share.objects.filter(record_id=record_id, container_id=place, owner=owner,
                                               subject_id=subject_id, ended_at=None).first())

    def given(self, place: UUID, owner: str, subject_id: str) -> list[e.Share]:
        return self.all(m.Share.objects.filter(container_id=place, owner=owner, subject_id=subject_id,
                                               ended_at=None).order_by("id"))

    def page_of(self, place: UUID) -> Any:
        return m.Share.objects.filter(container_id=place, owner="", ended_at=None)

    def page(self, place: Any, after: str | None, limit: int) -> list[e.Share]:
        return super().page(self.page_of(place), after, limit)


class Checks(_Rows):
    def of(self, records: Collection[UUID]) -> list[e.Check]:
        return self.all(m.Check.objects.filter(record_id__in=records).order_by("at", "id"))

    def by(self, person: UUID) -> list[e.Check]:
        return self.all(m.Check.objects.filter(person_id=person).order_by("id"))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.kinds = Kinds(m.Kind, e.Kind)
        self.records = Records(m.Record, e.Record)
        self.shares = Shares(m.Share, e.Share)
        self.checks = Checks(m.Check, e.Check)
