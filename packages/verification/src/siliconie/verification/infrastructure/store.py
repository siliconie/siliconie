"""Verification's records in Django."""
from __future__ import annotations

from collections.abc import Collection
from dataclasses import fields
from typing import Any
from uuid import UUID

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

    def get(self, key: UUID) -> Any:
        return self.out(self.model.objects.filter(id=key).first())

    def locked(self, key: UUID) -> Any:
        return self.out(self.model.objects.select_for_update().filter(id=key).first())

    def add(self, item: Any) -> None:
        self.model.objects.create(**{k: getattr(item, k) for k in self.names})

    def save(self, item: Any) -> None:
        self.model.objects.filter(id=item.id).update(**{k: getattr(item, k) for k in self.names if k != "id"})


class Claims(_Rows):
    def page(self, after: str | None, limit: int, *, place: UUID | None = None, own: bool | None = None,
             person: UUID | None = None, statuses: Collection[str] = (), kind: str = "",
             places: Collection[UUID] | None = None) -> list[e.Claim]:
        rows = m.Claim.objects.all()
        if places is not None:
            rows = rows.filter(container_id__in=list(places))
        if place is not None:
            rows = rows.filter(container_id=place)
        if own is not None:
            rows = rows.filter(own=own)
        if person is not None:
            rows = rows.filter(person_id=person)
        if statuses:
            rows = rows.filter(status__in=list(statuses))
        if kind:
            rows = rows.filter(kind=kind)
        if after:
            rows = rows.filter(id__lt=after)
        return self.all(rows.order_by("-id")[:limit])

    def open_of(self, place: UUID, own: bool, person: UUID | None, kind: str) -> e.Claim | None:
        rows = m.Claim.objects.filter(container_id=place, own=own, kind=kind, status__in=list(e.OPEN))
        if own:
            rows = rows.filter(person_id=person)
        return self.out(rows.first())

    def verified_of(self, place: UUID | None, own: bool, person: UUID | None) -> list[e.Claim]:
        rows = m.Claim.objects.filter(own=own, status=e.VERIFIED)
        rows = rows.filter(person_id=person) if own else rows.filter(container_id=place)
        return self.all(rows.order_by("id"))

    def of_person(self, person: UUID) -> list[e.Claim]:
        return self.all(m.Claim.objects.filter(own=True, person_id=person).order_by("id"))


class Evidences(_Rows):
    def of(self, claim: UUID) -> list[e.Evidence]:
        return self.all(m.Evidence.objects.filter(claim_id=claim).order_by("added_at", "id"))

    def uses_file(self, file_id: UUID) -> bool:
        return m.Evidence.objects.filter(file_id=file_id).exists()


@plugin("django", default=True)
class DjangoStore(Store):
    label = "Django"

    def __init__(self) -> None:
        self.claims = Claims(m.Claim, e.Claim)
        self.evidence = Evidences(m.Evidence, e.Evidence)
