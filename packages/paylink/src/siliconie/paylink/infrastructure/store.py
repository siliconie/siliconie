"""The Django store."""
from __future__ import annotations

from dataclasses import fields
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.db.models import F

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


def _record(cls, row) -> Any:
    return cls(**{f.name: getattr(row, f.name) for f in fields(cls)})


def _values(item) -> dict[str, Any]:
    return {f.name: getattr(item, f.name) for f in fields(item) if f.name != "id"}


class Links:
    def add(self, link: e.Link) -> None:
        m.Link.objects.create(id=link.id, **_values(link))

    def get(self, link_id: UUID) -> e.Link | None:
        row = m.Link.objects.filter(id=link_id).first()
        return None if row is None else _record(e.Link, row)

    def by_slug(self, slug: str) -> e.Link | None:
        row = m.Link.objects.filter(slug=slug).first()
        return None if row is None else _record(e.Link, row)

    def save(self, link: e.Link) -> None:
        values = _values(link)
        for counted in ("use_count", "collected"):  # only ``counted`` changes these
            values.pop(counted)
        m.Link.objects.filter(id=link.id).update(**values)

    def counted(self, link_id: UUID, amount: str) -> None:
        m.Link.objects.filter(id=link_id).update(use_count=F("use_count") + 1,
                                                 collected=F("collected") + Decimal(amount))

    def page(self, container_id: UUID, before: str | None, limit: int) -> list[e.Link]:
        rows = m.Link.objects.filter(container_id=container_id)
        if before:
            rows = rows.filter(id__lt=before)
        return [_record(e.Link, r) for r in rows.order_by("-id")[:limit]]


class Payments:
    def add(self, p: e.LinkPayment) -> None:
        m.LinkPayment.objects.create(id=p.id, **_values(p))

    def get(self, payment_id: UUID) -> e.LinkPayment | None:
        row = m.LinkPayment.objects.filter(id=payment_id).first()
        return None if row is None else _record(e.LinkPayment, row)

    def save(self, p: e.LinkPayment) -> None:
        m.LinkPayment.objects.filter(id=p.id).update(**_values(p))

    def page(self, container_id: UUID, before: str | None, limit: int, *,
             link_id: UUID | None = None) -> list[e.LinkPayment]:
        rows = m.LinkPayment.objects.filter(container_id=container_id)
        if link_id is not None:
            rows = rows.filter(link_id=link_id)
        if before:
            rows = rows.filter(id__lt=before)
        return [_record(e.LinkPayment, r) for r in rows.order_by("-id")[:limit]]


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.links, self.payments = Links(), Payments()
