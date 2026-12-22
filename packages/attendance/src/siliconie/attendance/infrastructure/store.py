"""Attendance's records in Django."""
from __future__ import annotations

from collections.abc import Collection
from dataclasses import fields
from datetime import date
from typing import Any
from uuid import UUID

from django.db.models import Sum

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


class _Rows:
    def __init__(self, model: Any, entity: Any, keys: dict[str, str] | None = None) -> None:
        self.model, self.entity = model, entity
        self.names = [f.name for f in fields(entity)]
        self.keys = keys or {}

    def out(self, row: Any) -> Any:
        return self.entity(**{k: getattr(row, self.keys.get(k, k)) for k in self.names}) if row is not None else None

    def all(self, rows: Any) -> list[Any]:
        return [self.out(r) for r in rows]

    def values(self, item: Any) -> dict[str, Any]:
        return {self.keys.get(k, k): getattr(item, k) for k in self.names}

    def get(self, key: UUID) -> Any:
        return self.out(self.model.objects.filter(id=key).first())

    def locked(self, key: UUID) -> Any:
        return self.out(self.model.objects.select_for_update().filter(id=key).first())

    def many(self, ids: Collection[UUID]) -> list[Any]:
        return self.all(self.model.objects.filter(id__in=list(ids)).order_by("id"))

    def add(self, item: Any) -> None:
        self.model.objects.create(**self.values(item))

    def save(self, item: Any) -> None:
        values = self.values(item)
        values.pop("id")
        self.model.objects.filter(id=item.id).update(**values)

    def remove(self, key: UUID) -> None:
        self.model.objects.filter(id=key).delete()


class Days(_Rows):
    def find(self, place: UUID, person_id: UUID, day: date, *, lock: bool = False) -> e.Day | None:
        rows = m.Day.objects.select_for_update() if lock else m.Day.objects
        return self.out(rows.filter(container_id=place, person_id=person_id, day=day).first())

    def open_of(self, place: UUID, person_id: UUID) -> e.Day | None:
        rows = m.Day.objects.filter(container_id=place, person_id=person_id, check_in_at__isnull=False,
                                    check_out_at__isnull=True)
        return self.out(rows.order_by("-check_in_at").first())

    def between(self, place: UUID, start: date, end: date, *, people: Collection[UUID] | None = None,
                status: str = "") -> list[e.Day]:
        rows = m.Day.objects.filter(container_id=place, day__gte=start, day__lte=end)
        if people is not None:
            rows = rows.filter(person_id__in=list(people))
        if status:
            rows = rows.filter(status=status)
        return self.all(rows.order_by("day", "check_in_at", "id")[:5000])

    def hold(self, place: UUID, person_id: UUID, start: date, end: date, sheet_id: UUID | None) -> None:
        m.Day.objects.filter(container_id=place, person_id=person_id, day__gte=start, day__lte=end).update(
            sheet_id=sheet_id)

    def let_go(self, sheet_id: UUID) -> None:
        m.Day.objects.filter(sheet_id=sheet_id).update(sheet_id=None)

    def everywhere(self, person_id: UUID) -> list[e.Day]:
        return self.all(m.Day.objects.filter(person_id=person_id).order_by("day", "id"))


class _Claims(_Rows):
    def page(self, place: UUID, after: str | None, limit: int, *, status: str = "", person: UUID | None = None,
             approver: UUID | None = None) -> list[Any]:
        rows = self.model.objects.filter(container_id=place)
        if status:
            rows = rows.filter(status=status)
        if person is not None:
            rows = rows.filter(person_id=person)
        if approver is not None:
            rows = rows.filter(approver_id=approver)
        if after:
            rows = rows.filter(id__lt=after)
        return self.all(rows.order_by("-id")[:limit])

    def everywhere(self, person_id: UUID) -> list[Any]:
        return self.all(self.model.objects.filter(person_id=person_id).order_by("id"))


class Overtimes(_Claims):
    def active_on(self, place: UUID, person_id: UUID, day: date) -> e.Overtime | None:
        return self.out(m.Overtime.objects.filter(container_id=place, person_id=person_id, day=day,
                                                  status__in=e.ACTIVE).first())

    def approved_between(self, place: UUID, person_id: UUID, start: date, end: date) -> int:
        rows = m.Overtime.objects.filter(container_id=place, person_id=person_id, day__gte=start, day__lte=end,
                                         status=e.APPROVED)
        return int(rows.aggregate(s=Sum("minutes"))["s"] or 0)


class Sheets(_Claims):
    def overlapping(self, place: UUID, person_id: UUID, start: date, end: date) -> list[e.Sheet]:
        rows = m.Sheet.objects.filter(container_id=place, person_id=person_id, start_on__lte=end, end_on__gte=start)
        return self.all(rows.order_by("start_on"))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.days = Days(m.Day, e.Day)
        self.overtimes = Overtimes(m.Overtime, e.Overtime)
        self.sheets = Sheets(m.Sheet, e.Sheet)
