"""Fundraising's records in Django."""
from __future__ import annotations

from collections.abc import Collection
from dataclasses import fields
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.db.models import Count, Sum

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


class _Rows:
    def __init__(self, model: Any, entity: Any) -> None:
        self.model, self.entity = model, entity
        self.names = [f.name for f in fields(entity)]

    def out(self, row: Any) -> Any:
        return self.entity(**{k: getattr(row, k) for k in self.names}) if row is not None else None

    def all(self, rows: Any) -> list[Any]:
        return [self.out(r) for r in rows]

    def values(self, item: Any) -> dict[str, Any]:
        return {k: getattr(item, k) for k in self.names}

    def get(self, key: UUID) -> Any:
        return self.out(self.model.objects.filter(id=key).first())

    def locked(self, key: UUID) -> Any:
        return self.out(self.model.objects.select_for_update().filter(id=key).first())

    def add(self, item: Any) -> None:
        self.model.objects.create(**self.values(item))

    def save(self, item: Any) -> None:
        values = self.values(item)
        values.pop("id")
        self.model.objects.filter(id=item.id).update(**values)

    def remove(self, key: UUID) -> None:
        self.model.objects.filter(id=key).delete()


class Campaigns(_Rows):
    def page(self, place: UUID, after: str | None, limit: int, *, statuses: Collection[str] = (),
             visibilities: Collection[str] = ()) -> list[e.Campaign]:
        rows = m.Campaign.objects.filter(container_id=place)
        if statuses:
            rows = rows.filter(status__in=list(statuses))
        if visibilities:
            rows = rows.filter(visibility__in=list(visibilities))
        if after:
            rows = rows.filter(id__lt=after)
        return self.all(rows.order_by("-id")[:limit])


class Gifts(_Rows):
    def page(self, campaign_id: UUID, after: str | None, limit: int, *, statuses: Collection[str] = (),
             public: bool | None = None, person: UUID | None = None) -> list[e.Gift]:
        rows = m.Gift.objects.filter(campaign_id=campaign_id)
        if statuses:
            rows = rows.filter(status__in=list(statuses))
        if public is not None:
            rows = rows.filter(public=public)
        if person is not None:
            rows = rows.filter(person_id=person)
        if after:
            rows = rows.filter(id__lt=after)
        return self.all(rows.order_by("-id")[:limit])

    def totals(self, campaign_id: UUID) -> tuple[Decimal, int]:
        rows = m.Gift.objects.filter(campaign_id=campaign_id, status=e.RECEIVED)
        found = rows.aggregate(total=Sum("amount"), n=Count("id"))
        return found["total"] or Decimal("0.00"), found["n"] or 0

    def givers(self, campaign_id: UUID) -> list[UUID]:
        return list(m.Gift.objects.filter(campaign_id=campaign_id, status=e.RECEIVED).exclude(person_id=None)
                    .values_list("person_id", flat=True).distinct())

    def of_person(self, place: UUID, person: UUID) -> list[e.Gift]:
        return self.all(m.Gift.objects.filter(container_id=place, person_id=person).order_by("-id"))

    def everywhere(self, person: UUID) -> list[e.Gift]:
        return self.all(m.Gift.objects.filter(person_id=person).order_by("id"))


class Updates(_Rows):
    def of(self, campaign_id: UUID, limit: int = 50) -> list[e.Update]:
        return self.all(m.Update.objects.filter(campaign_id=campaign_id).order_by("-at")[:limit])


class Milestones(_Rows):
    def of(self, campaign_id: UUID) -> list[e.Milestone]:
        return self.all(m.Milestone.objects.filter(campaign_id=campaign_id).order_by("position", "id"))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.campaigns = Campaigns(m.Campaign, e.Campaign)
        self.gifts = Gifts(m.Gift, e.Gift)
        self.updates = Updates(m.Update, e.Update)
        self.milestones = Milestones(m.Milestone, e.Milestone)
