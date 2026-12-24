"""Leagues' records in Django."""
from __future__ import annotations

from dataclasses import fields
from typing import Any
from uuid import UUID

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


class Leagues(_Rows):
    def locked(self, key: UUID) -> e.League | None:
        return self.out(m.League.objects.select_for_update().filter(id=key).first())

    def of(self, place: UUID, *, status: str = "") -> list[e.League]:
        rows = m.League.objects.filter(container_id=place)
        if status:
            rows = rows.filter(status=status)
        return self.all(rows.order_by("-starts_at", "title", "id"))


class Entries(_Rows):
    def locked(self, key: UUID) -> e.Entry | None:
        return self.out(m.Entry.objects.select_for_update().filter(id=key).first())

    def of(self, league: UUID, statuses: tuple[str, ...] = ()) -> list[e.Entry]:
        rows = m.Entry.objects.filter(league_id=league)
        if statuses:
            rows = rows.filter(status__in=statuses)
        return self.all(rows.order_by("joined_at", "id"))

    def find(self, league: UUID, person: UUID) -> e.Entry | None:
        return self.out(m.Entry.objects.filter(league_id=league, person_id=person).first())

    def taken(self, league: UUID) -> int:
        return m.Entry.objects.filter(league_id=league, status__in=(e.PENDING, e.CONFIRMED)).count()

    def of_person(self, place: UUID, person: UUID) -> list[e.Entry]:
        return self.all(m.Entry.objects.filter(container_id=place, person_id=person).order_by("-joined_at")[:100])


class Matches(_Rows):
    def of(self, league: UUID) -> list[e.Match]:
        return self.all(m.Match.objects.filter(league_id=league).order_by("round", "at", "id"))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.leagues = Leagues(m.League, e.League)
        self.entries = Entries(m.Entry, e.Entry)
        self.matches = Matches(m.Match, e.Match)
