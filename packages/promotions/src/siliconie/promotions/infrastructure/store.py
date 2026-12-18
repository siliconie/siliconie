"""Promotions' records in Django."""
from __future__ import annotations

from dataclasses import fields
from uuid import UUID

from django.db.models import Count

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m

_P = [f.name for f in fields(e.Promotion)]
_R = [f.name for f in fields(e.Redemption)]


def _promotion(r: m.Promotion) -> e.Promotion:
    return e.Promotion(**{k: getattr(r, k) for k in _P})


def _redemption(r: m.Redemption) -> e.Redemption:
    return e.Redemption(**{k: getattr(r, k) for k in _R})


class Promotions:
    def get(self, promotion_id: UUID) -> e.Promotion | None:
        r = m.Promotion.objects.filter(id=promotion_id).first()
        return _promotion(r) if r else None

    def locked(self, promotion_id: UUID) -> e.Promotion | None:
        r = m.Promotion.objects.select_for_update().filter(id=promotion_id).first()
        return _promotion(r) if r else None

    def add(self, item: e.Promotion) -> None:
        m.Promotion.objects.create(**{k: getattr(item, k) for k in _P})

    def save(self, item: e.Promotion) -> None:
        m.Promotion.objects.filter(id=item.id).update(**{k: getattr(item, k) for k in _P if k != "id"})

    def delete(self, promotion_id: UUID) -> None:
        m.Promotion.objects.filter(id=promotion_id).delete()

    def of(self, place: UUID) -> list[e.Promotion]:
        return [_promotion(r) for r in m.Promotion.objects.filter(container_id=place).order_by("created_at")]

    def by_code(self, place: UUID, code: str) -> e.Promotion | None:
        r = m.Promotion.objects.filter(container_id=place, code=code).first()
        return _promotion(r) if r else None

    def page(self, place: UUID, after: str | None, limit: int) -> list[e.Promotion]:
        rows = m.Promotion.objects.filter(container_id=place)
        if after:
            rows = rows.filter(id__lt=after)
        return [_promotion(r) for r in rows.order_by("-id")[:limit]]


class Redemptions:
    def add(self, item: e.Redemption) -> None:
        m.Redemption.objects.create(**{k: getattr(item, k) for k in _R})

    def save(self, item: e.Redemption) -> None:
        m.Redemption.objects.filter(id=item.id).update(**{k: getattr(item, k) for k in _R if k != "id"})

    def held_for(self, reference: str) -> list[e.Redemption]:
        rows = m.Redemption.objects.filter(reference=reference, status=e.HELD)
        return [_redemption(r) for r in rows.order_by("at")]

    def counted(self, person: UUID, promotion_ids: list[UUID]) -> dict[UUID, int]:
        rows = (m.Redemption.objects.filter(person=person, promotion_id__in=promotion_ids, status=e.HELD)
                .values("promotion_id").annotate(n=Count("id")))
        return {r["promotion_id"]: r["n"] for r in rows}

    def any_of(self, promotion_id: UUID) -> bool:
        return m.Redemption.objects.filter(promotion_id=promotion_id).exists()

    def of_person(self, person: UUID) -> list[e.Redemption]:
        return [_redemption(r) for r in m.Redemption.objects.filter(person=person).order_by("at")]


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.promotions = Promotions()
        self.redemptions = Redemptions()
