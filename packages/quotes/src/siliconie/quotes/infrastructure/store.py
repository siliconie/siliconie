"""Quotes' records in Django."""
from __future__ import annotations

from dataclasses import fields
from typing import Any
from uuid import UUID

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


def _to(cls: Any, row: Any) -> Any:
    return cls(**{f.name: getattr(row, f.name) for f in fields(cls)}) if row is not None else None


def _values(item: Any) -> dict[str, Any]:
    return {f.name: getattr(item, f.name) for f in fields(item)}


class Asks:
    def get(self, key: UUID) -> e.Ask | None:
        return _to(e.Ask, m.QuoteRequest.objects.filter(id=key).first())

    def add(self, item: e.Ask) -> None:
        m.QuoteRequest.objects.create(**_values(item))

    def save(self, item: e.Ask) -> None:
        values = _values(item)
        values.pop("id")
        m.QuoteRequest.objects.filter(id=item.id).update(**values)

    def of(self, place: UUID, statuses: tuple[str, ...] = ()) -> list[e.Ask]:
        rows = m.QuoteRequest.objects.filter(container_id=place)
        if statuses:
            rows = rows.filter(status__in=statuses)
        return [_to(e.Ask, x) for x in rows.order_by("-created_at", "id")[:500]]

    def by(self, person: UUID) -> list[e.Ask]:
        rows = m.QuoteRequest.objects.filter(person_id=person).order_by("-created_at", "id")[:200]
        return [_to(e.Ask, x) for x in rows]


class Quotes:
    def get(self, key: UUID) -> e.Quote | None:
        return _to(e.Quote, m.Quote.objects.filter(id=key).first())

    def locked(self, key: UUID) -> e.Quote | None:
        return _to(e.Quote, m.Quote.objects.select_for_update().filter(id=key).first())

    def add(self, item: e.Quote) -> None:
        m.Quote.objects.create(**_values(item))

    def save(self, item: e.Quote) -> None:
        values = _values(item)
        values.pop("id")
        m.Quote.objects.filter(id=item.id).update(**values)

    def of(self, place: UUID, statuses: tuple[str, ...] = (), request: UUID | None = None) -> list[e.Quote]:
        rows = m.Quote.objects.filter(container_id=place)
        if statuses:
            rows = rows.filter(status__in=statuses)
        if request is not None:
            rows = rows.filter(request_id=request)
        return [_to(e.Quote, x) for x in rows.order_by("-created_at", "id")[:500]]

    def to(self, person: UUID) -> list[e.Quote]:
        rows = m.Quote.objects.filter(person_id=person).exclude(status=e.DRAFT).order_by("-created_at", "id")[:200]
        return [_to(e.Quote, x) for x in rows]

    def count(self, place: UUID, year: int) -> int:
        return m.Quote.objects.filter(container_id=place, number__startswith=f"Q-{year}-").count()


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.asks = Asks()
        self.quotes = Quotes()
