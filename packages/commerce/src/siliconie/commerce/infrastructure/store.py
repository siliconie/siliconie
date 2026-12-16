"""The Django store."""
from __future__ import annotations

from dataclasses import fields
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.db.models import Avg, Count

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


def _record(cls, row) -> Any:
    return cls(**{f.name: getattr(row, f.name) for f in fields(cls)})


def _values(item) -> dict[str, Any]:
    return {f.name: getattr(item, f.name) for f in fields(item) if f.name != "id"}


def _after(rows, after: str | None, limit: int):
    if after:
        rows = rows.filter(id__gt=after)
    return rows.order_by("id")[:limit]


class _Simple:
    model: Any
    entity: Any

    def add(self, item) -> None:
        self.model.objects.create(id=item.id, **_values(item))

    def save(self, item) -> None:
        self.model.objects.filter(id=item.id).update(**_values(item))

    def get(self, item_id: UUID):
        row = self.model.objects.filter(id=item_id).first()
        return _record(self.entity, row) if row else None

    def _all(self, rows) -> list:
        return [_record(self.entity, r) for r in rows]


class Carts(_Simple):
    model, entity = m.CartLine, e.CartLine

    def delete(self, ids: list[UUID]) -> None:
        m.CartLine.objects.filter(id__in=ids).delete()

    def of(self, person: UUID) -> list[e.CartLine]:
        return self._all(m.CartLine.objects.filter(person=person).order_by("added_at", "id"))


class Orders(_Simple):
    model, entity = m.Order, e.Order

    def locked(self, order_id: UUID) -> e.Order | None:
        row = m.Order.objects.select_for_update().filter(id=order_id).first()
        return _record(e.Order, row) if row else None

    def of_checkout(self, buyer: UUID, checkout: str) -> list[e.Order]:
        return self._all(m.Order.objects.filter(buyer=buyer, checkout=checkout).order_by("placed_at", "id"))

    def of_buyer(self, buyer: UUID, after: str | None, limit: int) -> list[e.Order]:
        return self._all(_after(m.Order.objects.filter(buyer=buyer), after, limit))

    def of_place(self, container_id: UUID, after: str | None, limit: int, *, status: str = "") -> list[e.Order]:
        rows = m.Order.objects.filter(container_id=container_id)
        if status:
            rows = rows.filter(status=status)
        return self._all(_after(rows, after, limit))

    def all_of_buyer(self, buyer: UUID) -> list[e.Order]:
        return self._all(m.Order.objects.filter(buyer=buyer).order_by("placed_at"))


class Lines(_Simple):
    model, entity = m.OrderLine, e.OrderLine

    def of(self, order_id: UUID) -> list[e.OrderLine]:
        return self._all(m.OrderLine.objects.filter(order_id=order_id).order_by("position"))

    def of_orders(self, ids: list[UUID]) -> list[e.OrderLine]:
        return self._all(m.OrderLine.objects.filter(order_id__in=ids).order_by("position"))


class Refunds(_Simple):
    model, entity = m.Refund, e.Refund

    def of(self, order_id: UUID) -> list[e.Refund]:
        return self._all(m.Refund.objects.filter(order_id=order_id).order_by("at"))

    def by_payment(self, payment_id: UUID) -> e.Refund | None:
        row = m.Refund.objects.select_for_update().filter(payment_id=payment_id).first()
        return _record(e.Refund, row) if row else None


class Returns(_Simple):
    model, entity = m.Return, e.Return

    def of_order(self, order_id: UUID) -> list[e.Return]:
        return self._all(m.Return.objects.filter(order_id=order_id).order_by("created_at"))

    def of_place(self, container_id: UUID, after: str | None, limit: int, *, status: str = "") -> list[e.Return]:
        rows = m.Return.objects.filter(container_id=container_id)
        if status:
            rows = rows.filter(status=status)
        return self._all(_after(rows, after, limit))


class Reviews(_Simple):
    model, entity = m.Review, e.Review

    def of_line(self, line_id: UUID) -> e.Review | None:
        row = m.Review.objects.filter(line_id=line_id).first()
        return _record(e.Review, row) if row else None

    def of_item(self, item_id: UUID, after: str | None, limit: int) -> list[e.Review]:
        return self._all(_after(m.Review.objects.filter(item_id=item_id), after, limit))

    def summary(self, item_id: UUID) -> tuple[int, Decimal | None]:
        found = m.Review.objects.filter(item_id=item_id).aggregate(n=Count("id"), avg=Avg("rating"))
        avg = found["avg"]
        return found["n"], None if avg is None else Decimal(str(avg)).quantize(Decimal("0.01"))

    def all_by(self, person: UUID) -> list[e.Review]:
        return self._all(m.Review.objects.filter(person=person).order_by("created_at"))

    def forget(self, person: UUID) -> int:
        return m.Review.objects.filter(person=person).delete()[0]


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.carts = Carts()
        self.orders = Orders()
        self.lines = Lines()
        self.refunds = Refunds()
        self.returns = Returns()
        self.reviews = Reviews()
