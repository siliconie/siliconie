"""Hiring's records in Django."""
from __future__ import annotations

from collections.abc import Collection
from dataclasses import fields
from typing import Any
from uuid import UUID

from django.db.models import Q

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


def _paged(rows: Any, after: str | None, limit: int) -> Any:
    if after:
        rows = rows.filter(id__lt=after)
    return rows.order_by("-id")[:limit]


class Openings(_Rows):
    def page(self, place: UUID, after: str | None, limit: int, *, status: str = "",
             public: bool = False) -> list[e.Opening]:
        rows = m.Opening.objects.filter(container_id=place)
        if status:
            rows = rows.filter(status=status)
        if public:
            rows = rows.filter(public=True)
        return self.all(_paged(rows, after, limit))


class Candidates(_Rows):
    def find(self, place: UUID, *, email: str = "", person: UUID | None = None) -> e.Candidate | None:
        rows = m.Candidate.objects.filter(container_id=place)
        if person is not None:
            return self.out(rows.filter(person_id=person).order_by("id").first())
        return self.out(rows.filter(email=email).order_by("id").first()) if email else None

    def page(self, place: UUID, after: str | None, limit: int, *, text: str = "") -> list[e.Candidate]:
        rows = m.Candidate.objects.filter(container_id=place)
        if text:
            rows = rows.filter(Q(name__icontains=text) | Q(email__icontains=text) | Q(phone__icontains=text))
        return self.all(_paged(rows, after, limit))

    def everywhere(self, person: UUID) -> list[e.Candidate]:
        return self.all(m.Candidate.objects.filter(person_id=person).order_by("id"))


class Applications(_Rows):
    def find(self, opening_id: UUID, candidate_id: UUID) -> e.Application | None:
        return self.out(m.Application.objects.filter(opening_id=opening_id, candidate_id=candidate_id).first())

    def of_opening(self, opening_id: UUID, *, stage: str = "", status: str = "") -> list[e.Application]:
        rows = m.Application.objects.filter(opening_id=opening_id)
        if stage:
            rows = rows.filter(stage=stage)
        if status:
            rows = rows.filter(status=status)
        return self.all(rows.order_by("id")[:5000])

    def of_candidates(self, ids: Collection[UUID]) -> list[e.Application]:
        return self.all(m.Application.objects.filter(candidate_id__in=list(ids)).order_by("id"))

    def hired(self, opening_id: UUID) -> int:
        return m.Application.objects.filter(opening_id=opening_id, status=e.HIRED).count()


class Interviews(_Rows):
    def of_application(self, application_id: UUID) -> list[e.Interview]:
        return self.all(m.Interview.objects.filter(application_id=application_id).order_by("starts_at", "id"))

    def of_interviewer(self, place: UUID, person: UUID, *, status: str = "") -> list[e.Interview]:
        rows = m.Interview.objects.filter(container_id=place, interviewers__contains=[str(person)])
        if status:
            rows = rows.filter(status=status)
        return self.all(rows.order_by("starts_at", "id")[:500])


class Offers(_Rows):
    def of_application(self, application_id: UUID) -> list[e.Offer]:
        return self.all(m.Offer.objects.filter(application_id=application_id).order_by("id"))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.openings = Openings(m.Opening, e.Opening)
        self.candidates = Candidates(m.Candidate, e.Candidate)
        self.applications = Applications(m.Application, e.Application)
        self.interviews = Interviews(m.Interview, e.Interview)
        self.offers = Offers(m.Offer, e.Offer)
