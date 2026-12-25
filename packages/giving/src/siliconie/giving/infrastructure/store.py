"""Giving's records in Django."""
from __future__ import annotations

from dataclasses import fields
from datetime import date
from typing import Any
from uuid import UUID

from django.db.models import F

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


class Funds(_Rows):
    def of(self, place: UUID) -> list[e.Fund]:
        return self.all(m.Fund.objects.filter(container_id=place).order_by("sort_order", "name", "id"))

    def with_code(self, place: UUID, code: str) -> e.Fund | None:
        return self.out(m.Fund.objects.filter(container_id=place, code=code).first())


class Gifts(_Rows):
    def of(self, place: UUID, *, since: date | None = None, until: date | None = None, fund: UUID | None = None,
           person: UUID | None = None, status: str = "", pledge: UUID | None = None,
           sheet: UUID | None = None) -> list[e.Gift]:
        rows = m.Gift.objects.filter(container_id=place)
        if since is not None:
            rows = rows.filter(given_on__gte=since)
        if until is not None:
            rows = rows.filter(given_on__lte=until)
        for name, value in (("fund_id", fund), ("person_id", person), ("pledge_id", pledge), ("sheet_id", sheet)):
            if value is not None:
                rows = rows.filter(**{name: value})
        if status:
            rows = rows.filter(status=status)
        return self.all(rows.order_by("-given_on", "-created_at", "id")[:5000])


class Pledges(_Rows):
    def of(self, place: UUID, *, person: UUID | None = None, status: str = "") -> list[e.Pledge]:
        rows = m.Pledge.objects.filter(container_id=place)
        if person is not None:
            rows = rows.filter(person_id=person)
        if status:
            rows = rows.filter(status=status)
        return self.all(rows.order_by("-starts_on", "id")[:500])


class Statements(_Rows):
    def of(self, place: UUID, *, person: UUID | None = None, year: int | None = None) -> list[e.Statement]:
        rows = m.Statement.objects.filter(container_id=place)
        if person is not None:
            rows = rows.filter(person_id=person)
        if year is not None:
            rows = rows.filter(year=year)
        return self.all(rows.order_by("-year", "-issued_at", "id")[:500])


class Counters:
    def take(self, place: UUID, kind: str, year: int) -> int:
        m.Counter.objects.get_or_create(container_id=place, kind=kind, year=year)
        m.Counter.objects.filter(container_id=place, kind=kind, year=year).update(last=F("last") + 1)
        return m.Counter.objects.get(container_id=place, kind=kind, year=year).last


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.funds = Funds(m.Fund, e.Fund)
        self.gifts = Gifts(m.Gift, e.Gift)
        self.pledges = Pledges(m.Pledge, e.Pledge)
        self.statements = Statements(m.Statement, e.Statement)
        self.counters = Counters()
