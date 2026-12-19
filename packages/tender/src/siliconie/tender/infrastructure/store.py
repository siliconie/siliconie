"""Tender's records in Django. Lists of ids are kept as JSON text."""
from __future__ import annotations

from dataclasses import fields
from datetime import datetime
from typing import Any
from uuid import UUID

from django.db import IntegrityError, transaction
from django.db.models import Q

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m

_IDS = {"needs", "documents"}


class _Rows:
    """One table, read and written as one of the domain's dataclasses."""

    def __init__(self, model: Any, entity: Any) -> None:
        self.model, self.entity = model, entity
        self.names = [f.name for f in fields(entity)]

    def out(self, row: Any) -> Any:
        if row is None:
            return None
        return self.entity(**{k: [UUID(x) for x in getattr(row, k)] if k in _IDS else getattr(row, k)
                              for k in self.names})

    def values(self, item: Any) -> dict[str, Any]:
        return {k: [str(x) for x in getattr(item, k)] if k in _IDS else getattr(item, k) for k in self.names}

    def all(self, rows: Any) -> list[Any]:
        return [self.out(r) for r in rows]

    def newest(self, rows: Any, after: str | None, limit: int) -> list[Any]:
        return self.all((rows.filter(id__lt=after) if after else rows).order_by("-id")[:limit])

    def get(self, key: UUID) -> Any:
        return self.out(self.model.objects.filter(id=key).first())

    def locked(self, key: UUID) -> Any:
        return self.out(self.model.objects.select_for_update().filter(id=key).first())

    def add(self, item: Any) -> Any:
        self.model.objects.create(**self.values(item))

    def save(self, item: Any) -> None:
        self.model.objects.filter(id=item.id).update(**{k: v for k, v in self.values(item).items() if k != "id"})

    def remove(self, key: UUID) -> None:
        self.model.objects.filter(id=key).delete()


class Tenders(_Rows):
    def page(self, place: UUID, status: str, after: str | None, limit: int) -> list[e.Tender]:
        rows = m.Tender.objects.filter(container_id=place)
        return self.newest(rows.filter(status=status) if status else rows, after, limit)

    def open_to_all(self, at: datetime, category: str, text: str, place: UUID | None, after: str | None, limit: int
                    ) -> list[e.Tender]:
        rows = m.Tender.objects.filter(status=e.OPEN, visibility=e.PUBLIC, closes_at__gt=at)
        if category:
            rows = rows.filter(category=category)
        if text:
            rows = rows.filter(Q(title__icontains=text) | Q(reference__icontains=text))
        if place is not None:
            rows = rows.filter(container_id=place)
        return self.newest(rows, after, limit)

    def open_to(self, at: datetime, place: UUID | None, person: UUID | None, after: str | None, limit: int
                ) -> list[e.Tender]:
        who = {"invitations__place_id": place} if place is not None else {"invitations__person_id": person}
        return self.newest(m.Tender.objects.filter(status=e.OPEN, closes_at__gt=at, **who), after, limit)

    def reference_used(self, place: UUID, reference: str, but: UUID) -> bool:
        return m.Tender.objects.filter(container_id=place, reference=reference).exclude(id=but).exists()


class Addenda(_Rows):
    def of(self, tender_id: UUID) -> list[e.Addendum]:
        return self.all(m.Addendum.objects.filter(tender_id=tender_id).order_by("number"))


class Questions(_Rows):
    def of(self, tender_id: UUID, *, answered: bool = False) -> list[e.Question]:
        rows = m.Question.objects.filter(tender_id=tender_id)
        return self.all((rows.exclude(answered_at=None) if answered else rows).order_by("id"))

    def by(self, person: UUID) -> list[e.Question]:
        return self.all(m.Question.objects.filter(person_id=person).order_by("id"))


class Invitations(_Rows):
    def of(self, tender_id: UUID) -> list[e.Invitation]:
        return self.all(m.Invitation.objects.filter(tender_id=tender_id).order_by("id"))

    def find(self, tender_id: UUID, place: UUID | None, person: UUID | None) -> e.Invitation | None:
        return self.out(m.Invitation.objects.filter(tender_id=tender_id, place_id=place, person_id=person).first())


class Bids(_Rows):
    def of(self, tender_id: UUID, *statuses: str) -> list[e.Bid]:
        return self.all(m.Bid.objects.filter(tender_id=tender_id, status__in=statuses).order_by("submitted_at", "id"))

    def count(self, tender_id: UUID, status: str) -> int:
        return m.Bid.objects.filter(tender_id=tender_id, status=status).count()

    def _by(self, place: UUID | None, person: UUID | None) -> Any:
        return m.Bid.objects.filter(place_id=place) if place is not None else \
            m.Bid.objects.filter(place_id=None, person_id=person)

    def live(self, tender_id: UUID, place: UUID | None, person: UUID | None) -> e.Bid | None:
        return self.out(self._by(place, person).filter(tender_id=tender_id).exclude(status=e.WITHDRAWN).first())

    def page(self, place: UUID | None, person: UUID | None, after: str | None, limit: int) -> list[e.Bid]:
        return self.newest(self._by(place, person), after, limit)

    def add(self, item: e.Bid) -> bool:
        try:
            with transaction.atomic():
                super().add(item)
        except IntegrityError:
            return False
        return True


class Awards(_Rows):
    def of(self, tender_id: UUID) -> list[e.Award]:
        return self.all(m.Award.objects.filter(tender_id=tender_id).order_by("id"))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.tenders = Tenders(m.Tender, e.Tender)
        self.addenda = Addenda(m.Addendum, e.Addendum)
        self.questions = Questions(m.Question, e.Question)
        self.invitations = Invitations(m.Invitation, e.Invitation)
        self.bids = Bids(m.Bid, e.Bid)
        self.awards = Awards(m.Award, e.Award)
