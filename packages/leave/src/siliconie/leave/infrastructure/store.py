"""Leave's records in Django."""
from __future__ import annotations

from collections.abc import Collection
from dataclasses import fields
from datetime import date
from decimal import Decimal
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


class Kinds(_Rows):
    def of(self, place: UUID, *, archived: bool = False) -> list[e.Kind]:
        return self.all(m.Kind.objects.filter(container_id=place, archived=archived).order_by("name"))

    def named(self, place: UUID, name: str) -> e.Kind | None:
        return self.out(m.Kind.objects.filter(container_id=place, name__iexact=name).first())


class Balances(_Rows):
    def find(self, place: UUID, person_id: UUID, kind_id: UUID, year: int, *, lock: bool = False) -> e.Balance | None:
        rows = m.Balance.objects.select_for_update() if lock else m.Balance.objects
        return self.out(rows.filter(container_id=place, person_id=person_id, kind_id=kind_id, year=year).first())

    def of_person(self, place: UUID, person_id: UUID, year: int) -> list[e.Balance]:
        return self.all(m.Balance.objects.filter(container_id=place, person_id=person_id, year=year).order_by("id"))

    def of_year(self, place: UUID, year: int) -> list[e.Balance]:
        return self.all(m.Balance.objects.filter(container_id=place, year=year).order_by("id"))

    def everywhere(self, person_id: UUID) -> list[e.Balance]:
        return self.all(m.Balance.objects.filter(person_id=person_id).order_by("year", "id"))


class Holidays(_Rows):
    def between(self, place: UUID, start: date, end: date) -> list[e.Holiday]:
        return self.all(m.Holiday.objects.filter(container_id=place, day__gte=start, day__lte=end).order_by("day"))

    def on(self, place: UUID, day: date) -> e.Holiday | None:
        return self.out(m.Holiday.objects.filter(container_id=place, day=day).first())


class Requests(_Rows):
    def overlapping(self, place: UUID, person_id: UUID, start: date, end: date) -> list[e.Request]:
        rows = m.Request.objects.filter(container_id=place, person_id=person_id, status__in=e.HOLDING,
                                        start_on__lte=end, end_on__gte=start)
        return self.all(rows.order_by("start_on"))

    def used(self, place: UUID, person_id: UUID, kind_id: UUID, year: int) -> tuple[Decimal, Decimal]:
        rows = m.Request.objects.filter(container_id=place, person_id=person_id, kind_id=kind_id,
                                        start_on__year=year)
        taken = rows.filter(status=e.APPROVED).aggregate(s=Sum("days"))["s"] or Decimal(0)
        waiting = rows.filter(status=e.PENDING).aggregate(s=Sum("days"))["s"] or Decimal(0)
        return Decimal(taken), Decimal(waiting)

    def page(self, place: UUID, after: str | None, limit: int, *, statuses: Collection[str] = (),
             person: UUID | None = None, approver: UUID | None = None, kind: UUID | None = None) -> list[e.Request]:
        rows = m.Request.objects.filter(container_id=place)
        if statuses:
            rows = rows.filter(status__in=list(statuses))
        if person is not None:
            rows = rows.filter(person_id=person)
        if approver is not None:
            rows = rows.filter(approver_id=approver)
        if kind is not None:
            rows = rows.filter(kind_id=kind)
        if after:
            rows = rows.filter(id__lt=after)
        return self.all(rows.order_by("-id")[:limit])

    def away(self, place: UUID, start: date, end: date, *, people: Collection[UUID] | None = None) -> list[e.Request]:
        rows = m.Request.objects.filter(container_id=place, status=e.APPROVED, start_on__lte=end, end_on__gte=start)
        if people is not None:
            rows = rows.filter(person_id__in=list(people))
        return self.all(rows.order_by("start_on", "id")[:2000])

    def everywhere(self, person_id: UUID) -> list[e.Request]:
        return self.all(m.Request.objects.filter(person_id=person_id).order_by("start_on", "id"))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.kinds = Kinds(m.Kind, e.Kind)
        self.balances = Balances(m.Balance, e.Balance)
        self.holidays = Holidays(m.Holiday, e.Holiday)
        self.requests = Requests(m.Request, e.Request)
