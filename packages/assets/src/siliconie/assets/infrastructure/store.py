"""Assets' records in Django."""
from __future__ import annotations

from dataclasses import fields
from uuid import UUID

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m

_FIELDS = [f.name for f in fields(e.Asset)]


def _asset(r: m.Asset) -> e.Asset:
    return e.Asset(**{k: getattr(r, k) for k in _FIELDS})


def _values(x: e.Asset) -> dict:
    return {k: getattr(x, k) for k in _FIELDS if k != "id"}


class Assets:
    def get(self, asset_id: UUID) -> e.Asset | None:
        r = m.Asset.objects.filter(id=asset_id).first()
        return _asset(r) if r else None

    def add(self, item: e.Asset) -> None:
        m.Asset.objects.create(id=item.id, **_values(item))

    def save(self, item: e.Asset) -> None:
        m.Asset.objects.filter(id=item.id).update(**_values(item))

    def of(self, container_id: UUID, kinds: list[str] | None = None, *, retired: bool = True) -> list[e.Asset]:
        rows = m.Asset.objects.filter(container_id=container_id)
        if kinds:
            rows = rows.filter(kind__in=kinds)
        if not retired:
            rows = rows.exclude(status=e.RETIRED)
        return [_asset(r) for r in rows.order_by("kind", "name", "id")]


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.assets = Assets()
