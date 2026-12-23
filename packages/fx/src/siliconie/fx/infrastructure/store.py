"""Fx's records in Django."""
from __future__ import annotations

from dataclasses import fields
from datetime import datetime
from uuid import UUID

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m

NAMES = [f.name for f in fields(e.Rate)]


def _out(row: m.Rate | None) -> e.Rate | None:
    return None if row is None else e.Rate(**{k: getattr(row, k) for k in NAMES})


class Rates:
    def get(self, key: UUID) -> e.Rate | None:
        return _out(m.Rate.objects.filter(id=key).first())

    def add(self, x: e.Rate) -> None:
        m.Rate.objects.create(**{k: getattr(x, k) for k in NAMES})

    def delete(self, key: UUID) -> None:
        m.Rate.objects.filter(id=key).delete()

    def latest(self, place: UUID | None, base: str, quote: str, at: datetime) -> e.Rate | None:
        return _out(m.Rate.objects.filter(container_id=place, base=base, quote=quote, effective_at__lte=at)
                    .order_by("-effective_at", "-id").first())

    def page(self, place: UUID | None, after: str | None, limit: int, base: str = "", quote: str = "") -> list[e.Rate]:
        rows = m.Rate.objects.filter(container_id=place)
        if base:
            rows = rows.filter(base=base)
        if quote:
            rows = rows.filter(quote=quote)
        if after:
            rows = rows.filter(id__lt=after)
        return [_out(r) for r in rows.order_by("-id")[:limit]]


@plugin("django", default=True)
class DjangoStore(Store):
    label = "Django"

    def __init__(self) -> None:
        self.rates = Rates()
