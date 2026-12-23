"""Rewards' records in Django."""
from __future__ import annotations

from dataclasses import fields
from typing import Any
from uuid import UUID

from django.db.models import Q

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


class _Rows:
    def __init__(self, model: Any, entity: Any) -> None:
        self.model, self.entity = model, entity
        self.names = [f.name for f in fields(entity)]

    def out(self, row: Any) -> Any:
        return None if row is None else self.entity(**{k: getattr(row, k) for k in self.names})

    def get(self, key: UUID) -> Any:
        return self.out(self.model.objects.filter(id=key).first())

    def locked(self, key: UUID) -> Any:
        return self.out(self.model.objects.select_for_update().filter(id=key).first())

    def add(self, x: Any) -> None:
        self.model.objects.create(**{k: getattr(x, k) for k in self.names})

    def save(self, x: Any) -> None:
        self.model.objects.filter(id=x.id).update(**{k: getattr(x, k) for k in self.names if k != "id"})


class AllPoints(_Rows):
    def by_code(self, place: UUID, code: str) -> e.Points | None:
        return self.out(m.Points.objects.filter(container_id=place, code=code).first())

    def of(self, place: UUID) -> list[e.Points]:
        return [self.out(r) for r in m.Points.objects.filter(container_id=place).order_by("code")]


class Balances:
    def locked(self, points: UUID, person: UUID, place: UUID) -> int:
        row, _ = m.Balance.objects.get_or_create(points_id=points, person_id=person,
                                                 defaults={"container_id": place})
        return m.Balance.objects.select_for_update().get(id=row.id).balance

    def set(self, points: UUID, person: UUID, value: int) -> None:
        m.Balance.objects.filter(points_id=points, person_id=person).update(balance=value)

    def of(self, points: UUID, person: UUID) -> int:
        row = m.Balance.objects.filter(points_id=points, person_id=person).first()
        return row.balance if row else 0

    def page(self, points: UUID, after: str | None, limit: int) -> list[tuple[str, UUID, int]]:
        rows = m.Balance.objects.filter(points_id=points).exclude(balance=0)
        if after:
            rows = rows.filter(id__lt=after)
        return [(str(r.id), r.person_id, r.balance) for r in rows.order_by("-id")[:limit]]

    def everywhere(self, person: UUID) -> list[tuple[UUID, UUID, int]]:
        return [(r.container_id, r.points_id, r.balance) for r in m.Balance.objects.filter(person_id=person)]


class Entries(_Rows):
    def by_key(self, points: UUID, key: str) -> e.Entry | None:
        return self.out(m.Entry.objects.filter(points_id=points, key=key).first())

    def page(self, place: UUID, person: UUID | None, after: str | None, limit: int) -> list[e.Entry]:
        rows = m.Entry.objects.filter(container_id=place)
        if person:
            rows = rows.filter(person_id=person)
        if after:
            rows = rows.filter(id__lt=after)
        return [self.out(r) for r in rows.order_by("-id")[:limit]]

    def everywhere(self, person: UUID) -> list[e.Entry]:
        return [self.out(r) for r in m.Entry.objects.filter(person_id=person).order_by("id")]

    def clear_reasons(self, person: UUID) -> int:
        return m.Entry.objects.filter(person_id=person).exclude(reason="").update(reason="")


class Offers(_Rows):
    def of(self, place: UUID) -> list[e.Offer]:
        return [self.out(r) for r in m.Offer.objects.filter(container_id=place).order_by("price", "name")]


class Redemptions(_Rows):
    def taken(self, offer: UUID, person: UUID) -> int:
        return m.Redemption.objects.filter(offer_id=offer, person_id=person).filter(
            ~Q(status=e.CANCELLED)).count()

    def page(self, place: UUID, person: UUID | None, status: str, after: str | None, limit: int) -> list[e.Redemption]:
        rows = m.Redemption.objects.filter(container_id=place)
        if person:
            rows = rows.filter(person_id=person)
        if status:
            rows = rows.filter(status=status)
        if after:
            rows = rows.filter(id__lt=after)
        return [self.out(r) for r in rows.order_by("-id")[:limit]]


@plugin("django", default=True)
class DjangoStore(Store):
    label = "Django"

    def __init__(self) -> None:
        self.points = AllPoints(m.Points, e.Points)
        self.balances = Balances()
        self.entries = Entries(m.Entry, e.Entry)
        self.offers = Offers(m.Offer, e.Offer)
        self.redemptions = Redemptions(m.Redemption, e.Redemption)
