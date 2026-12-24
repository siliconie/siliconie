"""AI's records in Django."""
from __future__ import annotations

from dataclasses import fields
from datetime import datetime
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

    def add(self, item: Any) -> None:
        self.model.objects.create(**{k: getattr(item, k) for k in self.names})

    def save(self, item: Any) -> None:
        self.model.objects.filter(id=item.id).update(**{k: getattr(item, k) for k in self.names if k != "id"})


class Consents(_Rows):
    def of(self, person: UUID, place: UUID) -> e.Consent | None:
        return self.out(m.Consent.objects.filter(person_id=person, container_id=place).first())

    def everywhere(self, person: UUID) -> list[e.Consent]:
        return self.all(m.Consent.objects.filter(person_id=person).order_by("id"))


class Drafts(_Rows):
    def get(self, draft_id: UUID) -> e.Draft | None:
        return self.out(m.Draft.objects.filter(id=draft_id).first())

    def page(self, place: UUID, after: str | None, limit: int, *, person: UUID | None = None,
             task: str = "") -> list[e.Draft]:
        rows = m.Draft.objects.filter(container_id=place)
        if person is not None:
            rows = rows.filter(person_id=person)
        if task:
            rows = rows.filter(task=task)
        if after:
            rows = rows.filter(id__lt=after)
        return self.all(rows.order_by("-id")[:limit])

    def count(self, place: UUID, since: datetime, *, person: UUID | None = None) -> int:
        rows = m.Draft.objects.filter(container_id=place, created_at__gte=since)
        if person is not None:
            rows = rows.filter(person_id=person)
        return rows.count()

    def totals(self, place: UUID, since: datetime) -> dict[str, dict[str, int]]:
        rows = (m.Draft.objects.filter(container_id=place, created_at__gte=since).values("provider")
                .annotate(requests=Count("id"), tokens_in=Sum("tokens_in"), tokens_out=Sum("tokens_out")))
        return {r["provider"] or "none": {"requests": r["requests"], "tokens_in": r["tokens_in"] or 0,
                                          "tokens_out": r["tokens_out"] or 0} for r in rows}

    def everywhere(self, person: UUID) -> list[e.Draft]:
        return self.all(m.Draft.objects.filter(person_id=person).order_by("id"))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.consents = Consents(m.Consent, e.Consent)
        self.drafts = Drafts(m.Draft, e.Draft)
