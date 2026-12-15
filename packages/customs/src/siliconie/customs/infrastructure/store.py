"""Customs' records in Django."""
from __future__ import annotations

from dataclasses import fields
from uuid import UUID

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


def _record(cls, row):
    return cls(**{f.name: getattr(row, f.name) for f in fields(cls)})


def _values(item) -> dict:
    return {f.name: getattr(item, f.name) for f in fields(item) if f.name != "id"}


class Rates:
    def of(self, container_id: UUID) -> list[e.Rate]:
        rows = m.Rate.objects.filter(container_id=container_id).order_by("hs_prefix")
        return [_record(e.Rate, r) for r in rows]

    def put(self, item: e.Rate) -> e.Rate:
        row, _ = m.Rate.objects.update_or_create(
            container_id=item.container_id, hs_prefix=item.hs_prefix,
            defaults={"duty": item.duty, "excise": item.excise, "vat": item.vat, "label": item.label},
            create_defaults={"id": item.id, "duty": item.duty, "excise": item.excise, "vat": item.vat,
                             "label": item.label})
        return _record(e.Rate, row)

    def remove(self, container_id: UUID, hs_prefix: str) -> bool:
        return m.Rate.objects.filter(container_id=container_id, hs_prefix=hs_prefix).delete()[0] > 0


class Declarations:
    def get(self, declaration_id: UUID) -> e.Declaration | None:
        r = m.Declaration.objects.filter(id=declaration_id).first()
        return _record(e.Declaration, r) if r else None

    def locked(self, declaration_id: UUID) -> e.Declaration | None:
        r = m.Declaration.objects.select_for_update().filter(id=declaration_id).first()
        return _record(e.Declaration, r) if r else None

    def add(self, item: e.Declaration) -> None:
        m.Declaration.objects.create(id=item.id, **_values(item))

    def save(self, item: e.Declaration) -> None:
        m.Declaration.objects.filter(id=item.id).update(**_values(item))

    def _page(self, rows, status: str, after: UUID | None, limit: int) -> list[e.Declaration]:
        if status:
            rows = rows.filter(status=status)
        if after:
            rows = rows.filter(id__lt=after)
        return [_record(e.Declaration, r) for r in rows.order_by("-id")[:limit]]

    def of_agent(self, place: UUID, status: str, after: UUID | None, limit: int) -> list[e.Declaration]:
        return self._page(m.Declaration.objects.filter(container_id=place), status, after, limit)

    def of_client(self, place: UUID, status: str, after: UUID | None, limit: int) -> list[e.Declaration]:
        return self._page(m.Declaration.objects.filter(client_id=place).exclude(status="draft"), status, after,
                          limit)


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.rates = Rates()
        self.declarations = Declarations()
