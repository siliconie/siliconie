"""Sitelogs' records in Django, and the place's members from the container package."""
from __future__ import annotations

from dataclasses import fields
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import plugin

from ..application.ports import Members, Store
from ..domain import entities as e
from . import models as m


def _out(entity: Any, row: Any) -> Any:
    return entity(**{f.name: getattr(row, f.name) for f in fields(entity)}) if row is not None else None


def _values(x: Any) -> dict[str, Any]:
    return {f.name: getattr(x, f.name) for f in fields(x)}


class _Rows:
    model: Any
    entity: Any

    def get(self, key: UUID) -> Any:
        return _out(self.entity, self.model.objects.filter(id=key).first())

    def add(self, x: Any) -> None:
        self.model.objects.create(**_values(x))

    def save(self, x: Any) -> None:
        values = _values(x)
        values.pop("id")
        self.model.objects.filter(id=x.id).update(**values)


class Sites(_Rows):
    model, entity = m.Site, e.Site

    def of(self, place: UUID) -> list[e.Site]:
        return [_out(e.Site, x) for x in m.Site.objects.filter(container_id=place).order_by("name")[:500]]


class Logs(_Rows):
    model, entity = m.Log, e.Log

    def locked(self, key: UUID) -> e.Log | None:
        return _out(e.Log, m.Log.objects.select_for_update().filter(id=key).first())

    def on(self, site: UUID, day: date) -> e.Log | None:
        return _out(e.Log, m.Log.objects.filter(site_id=site, day=day).first())

    def between(self, site: UUID, first: date, last: date) -> list[e.Log]:
        rows = m.Log.objects.filter(site_id=site, day__gte=first, day__lte=last).order_by("day")
        return [_out(e.Log, x) for x in rows]

    def unsigned(self, place: UUID, status: str) -> list[e.Log]:
        rows = m.Log.objects.filter(container_id=place, status=status).order_by("day")[:200]
        return [_out(e.Log, x) for x in rows]


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.sites = Sites()
        self.logs = Logs()


@plugin("container", default=True)
class PlaceMembers(Members):
    def in_place(self, place: UUID, person: UUID) -> bool:
        return containers.is_member(person, place)
