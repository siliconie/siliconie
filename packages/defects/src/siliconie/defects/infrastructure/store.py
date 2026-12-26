"""Defects' records in Django, and the place's members from the container package."""
from __future__ import annotations

from dataclasses import fields
from typing import Any
from uuid import UUID

from django.db.models import F, Q

from siliconie.container.interface import api as containers
from siliconie.kernel import plugin

from ..application.ports import Members, Store
from ..domain import entities as e
from ..domain import rules
from . import models as m


def _out(entity: Any, row: Any) -> Any:
    return entity(**{f.name: getattr(row, f.name) for f in fields(entity)}) if row is not None else None


def _values(x: Any) -> dict[str, Any]:
    return {f.name: getattr(x, f.name) for f in fields(x)} | {"about_key": rules.key(x.about)}


class Defects:
    def get(self, key: UUID) -> e.Defect | None:
        return _out(e.Defect, m.Defect.objects.filter(id=key).first())

    def locked(self, key: UUID) -> e.Defect | None:
        return _out(e.Defect, m.Defect.objects.select_for_update().filter(id=key).first())

    def of(self, place: UUID, *, status: str | None, about: str | None, trade: str | None,
           assignee: UUID | None) -> list[e.Defect]:
        rows = m.Defect.objects.filter(container_id=place)
        if status:
            rows = rows.filter(status=status)
        if about:
            rows = rows.filter(about_key=about)
        if trade:
            rows = rows.filter(trade=trade.lower())
        if assignee:
            rows = rows.filter(assignee_id=assignee)
        return [_out(e.Defect, x) for x in rows.order_by("status", "due_on", "raised_at")[:1000]]

    def of_person(self, place: UUID, person: UUID) -> list[e.Defect]:
        rows = m.Defect.objects.filter(Q(assignee_id=person) | Q(raised_by=person), container_id=place)
        return [_out(e.Defect, x) for x in rows.order_by("status", "due_on", "raised_at")[:200]]

    def add(self, x: e.Defect) -> None:
        m.Defect.objects.create(**_values(x))

    def save(self, x: e.Defect) -> None:
        values = _values(x)
        values.pop("id")
        m.Defect.objects.filter(id=x.id).update(**values)


class Periods:
    def get(self, key: UUID) -> e.Period | None:
        return _out(e.Period, m.Period.objects.filter(id=key).first())

    def for_about(self, place: UUID, about: str) -> e.Period | None:
        return _out(e.Period, m.Period.objects.filter(container_id=place, about_key=about).first())

    def of(self, place: UUID) -> list[e.Period]:
        return [_out(e.Period, x) for x in m.Period.objects.filter(container_id=place).order_by("ends_on")[:500]]

    def add(self, x: e.Period) -> None:
        m.Period.objects.create(**_values(x))

    def save(self, x: e.Period) -> None:
        values = _values(x)
        values.pop("id")
        m.Period.objects.filter(id=x.id).update(**values)


class Counters:
    def next(self, place: UUID, year: int) -> int:
        m.Counter.objects.get_or_create(container_id=place, year=year)
        m.Counter.objects.filter(container_id=place, year=year).update(last=F("last") + 1)
        return m.Counter.objects.get(container_id=place, year=year).last


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.defects = Defects()
        self.periods = Periods()
        self.counters = Counters()


@plugin("container", default=True)
class PlaceMembers(Members):
    def in_place(self, place: UUID, person: UUID) -> bool:
        return containers.is_member(person, place)
