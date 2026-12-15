"""Roster's records in Django."""
from __future__ import annotations

from dataclasses import fields
from datetime import datetime
from uuid import UUID

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m

_CREW = [f.name for f in fields(e.Crew)]
_SHIFT = [f.name for f in fields(e.Shift)]


def _crew(r: m.Crew) -> e.Crew:
    return e.Crew(**{k: getattr(r, k) for k in _CREW})


def _shift(r: m.Shift) -> e.Shift:
    return e.Shift(**{k: getattr(r, k) for k in _SHIFT})


class Crews:
    def get(self, crew_id: UUID) -> e.Crew | None:
        r = m.Crew.objects.filter(id=crew_id).first()
        return _crew(r) if r else None

    def add(self, item: e.Crew) -> None:
        m.Crew.objects.create(**{k: getattr(item, k) for k in _CREW})

    def save(self, item: e.Crew) -> None:
        m.Crew.objects.filter(id=item.id).update(**{k: getattr(item, k) for k in _CREW if k != "id"})

    def of(self, container_id: UUID, skill: str = "", *, inactive: bool = True) -> list[e.Crew]:
        rows = m.Crew.objects.filter(container_id=container_id)
        if skill:
            rows = rows.filter(skills__contains=[skill])
        if not inactive:
            rows = rows.filter(active=True)
        return [_crew(r) for r in rows.order_by("name", "id")]

    def find(self, container_id: UUID, person: UUID) -> e.Crew | None:
        r = m.Crew.objects.filter(container_id=container_id, person=person).first()
        return _crew(r) if r else None

    def of_person(self, person: UUID) -> list[e.Crew]:
        return [_crew(r) for r in m.Crew.objects.filter(person=person).order_by("created_at")]


class Shifts:
    def get(self, shift_id: UUID) -> e.Shift | None:
        r = m.Shift.objects.filter(id=shift_id).first()
        return _shift(r) if r else None

    def add(self, item: e.Shift) -> None:
        m.Shift.objects.create(**{k: getattr(item, k) for k in _SHIFT})

    def save(self, item: e.Shift) -> None:
        m.Shift.objects.filter(id=item.id).update(**{k: getattr(item, k) for k in _SHIFT if k != "id"})

    def _overlapping(self, rows, start: datetime, end: datetime):
        """Shifts that touch [start, end]: one moment (start == end) finds the shift running then."""
        return rows.filter(starts_at__lte=end, ends_at__gt=start) if start == end else rows.filter(
            starts_at__lt=end, ends_at__gt=start)

    def between(self, container_id: UUID, start: datetime, end: datetime, crew_ids: list[UUID] | None = None
                ) -> list[e.Shift]:
        rows = m.Shift.objects.filter(container_id=container_id)
        if crew_ids is not None:
            rows = rows.filter(crew_id__in=crew_ids)
        return [_shift(r) for r in self._overlapping(rows, start, end).order_by("starts_at", "id")]

    def of_crew(self, crew_ids: list[UUID], start: datetime, end: datetime) -> list[e.Shift]:
        rows = m.Shift.objects.filter(crew_id__in=crew_ids)
        return [_shift(r) for r in self._overlapping(rows, start, end).order_by("starts_at", "id")]


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.crews = Crews()
        self.shifts = Shifts()
