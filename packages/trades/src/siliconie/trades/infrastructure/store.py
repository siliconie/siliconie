"""Trades' records in Django."""
from __future__ import annotations

from dataclasses import fields
from typing import Any
from uuid import UUID

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


def _out(row: Any) -> e.Trade | None:
    return e.Trade(**{f.name: getattr(row, f.name) for f in fields(e.Trade)}) if row is not None else None


def _values(item: e.Trade) -> dict[str, Any]:
    return {f.name: getattr(item, f.name) for f in fields(item)}


class Trades:
    def get(self, key: UUID) -> e.Trade | None:
        return _out(m.Trade.objects.filter(id=key).first())

    def locked(self, key: UUID) -> e.Trade | None:
        return _out(m.Trade.objects.select_for_update().filter(id=key).first())

    def add(self, item: e.Trade) -> None:
        m.Trade.objects.create(**_values(item))

    def save(self, item: e.Trade) -> None:
        values = _values(item)
        values.pop("id")
        m.Trade.objects.filter(id=item.id).update(**values)

    def of(self, place: UUID, stage: str = "") -> list[e.Trade]:
        rows = m.Trade.objects.filter(container_id=place)
        if stage:
            rows = rows.filter(stage=stage)
        return [_out(x) for x in rows.order_by("-created_at", "id")[:500]]

    def to(self, person: UUID) -> list[e.Trade]:
        return [_out(x) for x in m.Trade.objects.filter(person_id=person).order_by("-created_at", "id")[:200]]

    def from_lots(self, place: UUID, lots: list[UUID]) -> list[e.Trade]:
        return [_out(x) for x in m.Trade.objects.select_for_update().filter(container_id=place, lot_id__in=lots)
                .exclude(stage=e.CANCELLED).order_by("created_at", "id")]

    def by_quote(self, quote: UUID) -> e.Trade | None:
        return _out(m.Trade.objects.filter(quote_id=quote).first())

    def by_invoice(self, invoice: UUID) -> e.Trade | None:
        from django.db.models import Q

        return _out(m.Trade.objects.select_for_update().filter(Q(deposit_invoice=invoice) | Q(balance_invoice=invoice))
                    .first())

    def count(self, place: UUID, year: int) -> int:
        return m.Trade.objects.filter(container_id=place, reference__startswith=f"T-{year}-").count()


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.trades = Trades()
