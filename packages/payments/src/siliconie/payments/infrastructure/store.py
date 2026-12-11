"""The Django store: payments' repository on its own table. Records cross into the application as the domain's
dataclasses, whose field names are the model's column names."""
from __future__ import annotations

from dataclasses import fields
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.db.models import Q, Sum

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from ..domain.rules import mask
from . import models as m

WAITING = (e.PENDING, e.SENT, e.EXPIRED)  # refunds that may still give money back


class Payments:
    @staticmethod
    def _record(row: m.Payment) -> e.Payment:
        return e.Payment(**{f.name: getattr(row, f.name) for f in fields(e.Payment)})

    @staticmethod
    def _values(p: e.Payment) -> dict[str, Any]:
        return {x.name: getattr(p, x.name) for x in fields(p) if x.name != "id"}

    def add(self, p: e.Payment) -> None:
        m.Payment.objects.create(id=p.id, **self._values(p))

    def get(self, payment_id: UUID) -> e.Payment | None:
        row = m.Payment.objects.filter(id=payment_id).first()
        return None if row is None else self._record(row)

    def locked(self, payment_id: UUID) -> e.Payment | None:
        row = m.Payment.objects.select_for_update().filter(id=payment_id).first()
        return None if row is None else self._record(row)

    def save(self, p: e.Payment) -> None:
        m.Payment.objects.filter(id=p.id).update(**self._values(p))

    def by_provider_ref(self, provider: str, ref: str) -> list[e.Payment]:
        rows = m.Payment.objects.filter(provider=provider, provider_ref=ref).order_by("id")
        return [self._record(r) for r in rows[:10]]

    def page(self, container_id: UUID, before: str | None, limit: int, *, kind: str | None = None,
             status: str | None = None, purpose: str | None = None, reference: str | None = None,
             person: UUID | None = None) -> list[e.Payment]:
        rows = m.Payment.objects.filter(container_id=container_id)
        for name, value in (("kind", kind), ("status", status), ("purpose", purpose), ("reference", reference)):
            if value is not None:
                rows = rows.filter(**{name: value})
        if person is not None:
            rows = rows.filter(Q(person=person) | Q(created_by=person))
        if before:
            rows = rows.filter(id__lt=before)
        return [self._record(r) for r in rows.order_by("-id")[:limit]]

    def refunds_of(self, payment_id: UUID) -> list[e.Payment]:
        return [self._record(r) for r in m.Payment.objects.filter(refund_of=payment_id).order_by("id")]

    def refunding(self, payment_id: UUID) -> Decimal:
        total = m.Payment.objects.filter(refund_of=payment_id, status__in=WAITING).aggregate(t=Sum("amount"))["t"]
        return total or Decimal("0")

    def of_person(self, person_id: UUID, limit: int = 10000) -> list[e.Payment]:
        rows = m.Payment.objects.filter(Q(person=person_id) | Q(created_by=person_id)).order_by("id")
        return [self._record(r) for r in rows[:limit]]

    def forget_person(self, person_id: UUID) -> int:
        changed = 0
        for row in m.Payment.objects.filter(person=person_id):
            row.account, row.account_name, row.person = mask(row.account), "", None
            row.save(update_fields=["account", "account_name", "person"])
            changed += 1
        return changed + m.Payment.objects.filter(created_by=person_id).update(created_by=None)


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.payments = Payments()
