"""Claims' records in Django."""
from __future__ import annotations

from dataclasses import fields
from uuid import UUID

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m

_FIELDS = [f.name for f in fields(e.Claim)]


def _claim(r: m.Claim) -> e.Claim:
    return e.Claim(**{k: getattr(r, k) for k in _FIELDS})


def _page(rows, after: str | None, limit: int) -> list[e.Claim]:
    if after:
        rows = rows.filter(id__lt=after)
    return [_claim(r) for r in rows.order_by("-id")[:limit]]


class Claims:
    def get(self, claim_id: UUID) -> e.Claim | None:
        r = m.Claim.objects.filter(id=claim_id).first()
        return _claim(r) if r else None

    def locked(self, claim_id: UUID) -> e.Claim | None:
        r = m.Claim.objects.select_for_update().filter(id=claim_id).first()
        return _claim(r) if r else None

    def add(self, item: e.Claim) -> None:
        m.Claim.objects.create(**{k: getattr(item, k) for k in _FIELDS})

    def save(self, item: e.Claim) -> None:
        m.Claim.objects.filter(id=item.id).update(**{k: getattr(item, k) for k in _FIELDS if k != "id"})

    def open_for(self, subject_type: str, subject_id: str, person: UUID | None, place: UUID | None
                 ) -> e.Claim | None:
        rows = m.Claim.objects.filter(subject_type=subject_type, subject_id=subject_id, status=e.OPEN)
        rows = rows.filter(claimant_place=place) if place else rows.filter(claimant_person=person,
                                                                          claimant_place__isnull=True)
        r = rows.first()
        return _claim(r) if r else None

    def against(self, place: UUID, status: str, after: str | None, limit: int) -> list[e.Claim]:
        rows = m.Claim.objects.filter(container_id=place)
        return _page(rows.filter(status=status) if status else rows, after, limit)

    def by_place(self, place: UUID, after: str | None, limit: int) -> list[e.Claim]:
        return _page(m.Claim.objects.filter(claimant_place=place), after, limit)

    def by_person(self, person: UUID, after: str | None, limit: int) -> list[e.Claim]:
        return _page(m.Claim.objects.filter(claimant_person=person, claimant_place__isnull=True), after, limit)

    def all_by_person(self, person: UUID) -> list[e.Claim]:
        rows = m.Claim.objects.filter(claimant_person=person, claimant_place__isnull=True)
        return [_claim(r) for r in rows.order_by("created_at")]

    def about(self, subject_type: str, subject_id: str) -> list[e.Claim]:
        rows = m.Claim.objects.filter(subject_type=subject_type, subject_id=subject_id)
        return [_claim(r) for r in rows.order_by("created_at", "id")]


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.claims = Claims()
