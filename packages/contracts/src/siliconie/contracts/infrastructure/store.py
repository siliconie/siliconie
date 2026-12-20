"""Contracts' records in Django. Lists of files are kept as JSON text."""
from __future__ import annotations

from dataclasses import fields
from typing import Any
from uuid import UUID

from django.db import IntegrityError, transaction

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


class _Rows:
    """One table, read and written as one of the domain's dataclasses."""

    def __init__(self, model: Any, entity: Any) -> None:
        self.model, self.entity = model, entity
        self.names = [f.name for f in fields(entity)]

    def out(self, row: Any) -> Any:
        if row is None:
            return None
        return self.entity(**{k: [UUID(x) for x in getattr(row, k)] if k == "documents" else getattr(row, k)
                              for k in self.names})

    def values(self, item: Any) -> dict[str, Any]:
        return {k: [str(x) for x in getattr(item, k)] if k == "documents" else getattr(item, k) for k in self.names}

    def newest(self, rows: Any, after: str | None, limit: int) -> list[Any]:
        return [self.out(r) for r in (rows.filter(id__lt=after) if after else rows).order_by("-id")[:limit]]

    def get(self, key: UUID) -> Any:
        return self.out(self.model.objects.filter(id=key).first())

    def add(self, item: Any) -> Any:
        self.model.objects.create(**self.values(item))

    def save(self, item: Any) -> None:
        self.model.objects.filter(id=item.id).update(**{k: v for k, v in self.values(item).items() if k != "id"})

    def remove(self, key: UUID) -> None:
        self.model.objects.filter(id=key).delete()


class Contracts(_Rows):
    def locked(self, key: UUID) -> e.Contract | None:
        return self.out(m.Contract.objects.select_for_update().filter(id=key).first())

    def page(self, place: UUID, status: str, after: str | None, limit: int) -> list[e.Contract]:
        rows = m.Contract.objects.filter(container_id=place)
        return self.newest(rows.filter(status=status) if status else rows, after, limit)

    def of_contractor(self, place: UUID | None, person: UUID | None, after: str | None, limit: int
                      ) -> list[e.Contract]:
        who = {"place_id": place} if place is not None else {"place_id": None, "person_id": person}
        return self.newest(m.Contract.objects.filter(sent_at__isnull=False, **who)
                           .exclude(status__in=[e.DRAFT, e.APPROVING]), after, limit)

    def reference_used(self, place: UUID, reference: str, but: UUID) -> bool:
        return m.Contract.objects.filter(container_id=place, reference=reference).exclude(id=but).exists()

    def add(self, item: e.Contract) -> bool:
        try:
            with transaction.atomic():
                super().add(item)
        except IntegrityError:
            return False
        return True


class _OfContract(_Rows):
    order = "number"

    def of(self, contract_id: UUID) -> list[Any]:
        return [self.out(r) for r in self.model.objects.filter(contract_id=contract_id).order_by(self.order, "id")]


class Payments(_OfContract):
    order = "paid_on"

    def billed(self, billed_id: UUID) -> e.Payment | None:
        return self.out(m.Payment.objects.filter(billed_id=billed_id).first())


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.contracts = Contracts(m.Contract, e.Contract)
        self.changes = _OfContract(m.Change, e.Change)
        self.certificates = _OfContract(m.Certificate, e.Certificate)
        self.payments = Payments(m.Payment, e.Payment)
