"""Incidents' records in Django, and the place's members from the container package."""
from __future__ import annotations

from dataclasses import fields
from datetime import datetime
from typing import Any
from uuid import UUID

from django.db.models import F

from siliconie.container.interface import api as containers
from siliconie.kernel import plugin

from ..application.ports import Members, Store
from ..domain import entities as e
from . import models as m


def _out(row: Any) -> e.Incident | None:
    return e.Incident(**{f.name: getattr(row, f.name) for f in fields(e.Incident)}) if row is not None else None


def _values(x: e.Incident) -> dict[str, Any]:
    return {f.name: getattr(x, f.name) for f in fields(x)}


class Incidents:
    def get(self, key: UUID) -> e.Incident | None:
        return _out(m.Incident.objects.filter(id=key).first())

    def locked(self, key: UUID) -> e.Incident | None:
        return _out(m.Incident.objects.select_for_update().filter(id=key).first())

    def of(self, place: UUID, *, status: str | None, kind: str | None, start: datetime | None,
           end: datetime | None) -> list[e.Incident]:
        rows = m.Incident.objects.filter(container_id=place)
        if status:
            rows = rows.filter(status=status)
        if kind:
            rows = rows.filter(kind=kind)
        if start:
            rows = rows.filter(happened_at__gte=start)
        if end:
            rows = rows.filter(happened_at__lt=end)
        return [_out(x) for x in rows.order_by("-happened_at")[:2000]]

    def by(self, place: UUID, person: UUID) -> list[e.Incident]:
        rows = m.Incident.objects.filter(container_id=place, reported_by=person).order_by("-happened_at")[:200]
        return [_out(x) for x in rows]

    def add(self, x: e.Incident) -> None:
        m.Incident.objects.create(**_values(x))

    def save(self, x: e.Incident) -> None:
        values = _values(x)
        values.pop("id")
        m.Incident.objects.filter(id=x.id).update(**values)


class Counters:
    def next(self, place: UUID, year: int) -> int:
        m.Counter.objects.get_or_create(container_id=place, year=year)
        m.Counter.objects.filter(container_id=place, year=year).update(last=F("last") + 1)
        return m.Counter.objects.get(container_id=place, year=year).last


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.incidents = Incidents()
        self.counters = Counters()


@plugin("container", default=True)
class PlaceMembers(Members):
    def in_place(self, place: UUID, person: UUID) -> bool:
        return containers.is_member(person, place)
