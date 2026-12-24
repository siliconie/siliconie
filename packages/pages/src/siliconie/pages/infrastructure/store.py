"""Pages' records in Django."""
from __future__ import annotations

from dataclasses import fields
from typing import Any
from uuid import UUID

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m

NAMES = [f.name for f in fields(e.Site)]


def _out(row: Any) -> e.Site | None:
    return e.Site(**{k: getattr(row, k) for k in NAMES}) if row is not None else None


class Sites:
    def get(self, site_id: UUID) -> e.Site | None:
        return _out(m.Site.objects.filter(id=site_id).first())

    def of(self, place: UUID) -> e.Site | None:
        return _out(m.Site.objects.filter(container_id=place).first())

    def locked_of(self, place: UUID) -> e.Site | None:
        return _out(m.Site.objects.select_for_update().filter(container_id=place).first())

    def add(self, x: e.Site) -> None:
        m.Site.objects.create(**{k: getattr(x, k) for k in NAMES})

    def save(self, x: e.Site) -> None:
        m.Site.objects.filter(id=x.id).update(**{k: getattr(x, k) for k in NAMES if k != "id"})


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.sites = Sites()
