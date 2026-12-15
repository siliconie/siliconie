"""Pricing's records in Django."""
from __future__ import annotations

from dataclasses import fields
from uuid import UUID

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m

_FIELDS = [f.name for f in fields(e.Rate)]


def _rate(r: m.Rate) -> e.Rate:
    return e.Rate(**{k: getattr(r, k) for k in _FIELDS})


class Rates:
    def get(self, rate_id: UUID) -> e.Rate | None:
        r = m.Rate.objects.filter(id=rate_id).first()
        return _rate(r) if r else None

    def add(self, item: e.Rate) -> None:
        m.Rate.objects.create(**{k: getattr(item, k) for k in _FIELDS})

    def save(self, item: e.Rate) -> None:
        m.Rate.objects.filter(id=item.id).update(**{k: getattr(item, k) for k in _FIELDS if k != "id"})

    def delete(self, rate_id: UUID) -> None:
        m.Rate.objects.filter(id=rate_id).delete()

    def of(self, container_id: UUID, service: str = "") -> list[e.Rate]:
        rows = m.Rate.objects.filter(container_id=container_id)
        if service:
            rows = rows.filter(service=service)
        return [_rate(r) for r in rows.order_by("service", "name", "id")]


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.rates = Rates()
