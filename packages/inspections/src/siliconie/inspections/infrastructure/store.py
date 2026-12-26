"""Inspections' records in Django, and the place's members from the container package."""
from __future__ import annotations

from dataclasses import fields
from datetime import date
from typing import Any
from uuid import UUID

from django.db.models import F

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

    def locked(self, key: UUID) -> Any:
        return _out(self.entity, self.model.objects.select_for_update().filter(id=key).first())

    def extra(self, x: Any) -> dict[str, Any]:
        return {}

    def add(self, x: Any) -> None:
        self.model.objects.create(**_values(x), **self.extra(x))

    def save(self, x: Any) -> None:
        values = {**_values(x), **self.extra(x)}
        values.pop("id")
        self.model.objects.filter(id=x.id).update(**values)


class Checklists(_Rows):
    model, entity = m.Checklist, e.Checklist

    def of(self, place: UUID) -> list[e.Checklist]:
        return [_out(e.Checklist, x) for x in m.Checklist.objects.filter(container_id=place).order_by("name")[:500]]


class Inspections(_Rows):
    model, entity = m.Inspection, e.Inspection

    def extra(self, x: e.Inspection) -> dict[str, Any]:
        return {"about_key": f'{x.about["kind"]}:{x.about["id"]}' if x.about else ""}

    def of(self, place: UUID, *, status: str | None, kind: str | None, about: str | None) -> list[e.Inspection]:
        rows = m.Inspection.objects.filter(container_id=place)
        if status:
            rows = rows.filter(status=status)
        if kind:
            rows = rows.filter(kind=kind)
        if about:
            rows = rows.filter(about_key=about)
        return [_out(e.Inspection, x) for x in rows.order_by("-started_at")[:200]]


class Actions(_Rows):
    model, entity = m.Action, e.Action

    def of_inspection(self, inspection: UUID) -> list[e.Action]:
        return [_out(e.Action, x) for x in m.Action.objects.filter(inspection_id=inspection).order_by("created_at")]

    def open_in(self, place: UUID, *, before: date | None) -> list[e.Action]:
        rows = m.Action.objects.filter(container_id=place, status__in=["open", "done"])
        if before:
            rows = rows.filter(status="open", due_on__lt=before)
        return [_out(e.Action, x) for x in rows.order_by("due_on", "created_at")[:500]]

    def of_owner(self, owner: UUID, place: UUID | None) -> list[e.Action]:
        rows = m.Action.objects.filter(owner_id=owner, status__in=["open", "done"])
        if place:
            rows = rows.filter(container_id=place)
        return [_out(e.Action, x) for x in rows.order_by("due_on", "created_at")[:200]]


class Counters:
    def next(self, place: UUID, year: int) -> int:
        m.Counter.objects.get_or_create(container_id=place, year=year)
        m.Counter.objects.filter(container_id=place, year=year).update(last=F("last") + 1)
        return m.Counter.objects.get(container_id=place, year=year).last


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.checklists = Checklists()
        self.inspections = Inspections()
        self.actions = Actions()
        self.counters = Counters()


@plugin("container", default=True)
class PlaceMembers(Members):
    def in_place(self, place: UUID, person: UUID) -> bool:
        return containers.is_member(person, place)
