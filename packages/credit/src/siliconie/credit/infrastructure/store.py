"""Credit's records in Django."""
from __future__ import annotations

from dataclasses import fields
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.db.models import Count, DecimalField, ExpressionWrapper, F, Q, Sum, Window

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


class _Table:
    model: Any
    entity: Any

    def __init_subclass__(cls) -> None:
        cls.names = [f.name for f in fields(cls.entity)]

    def _read(self, r: Any) -> Any:
        return self.entity(**{k: getattr(r, k) for k in self.names}) if r is not None else None

    def get(self, key: UUID) -> Any:
        return self._read(self.model.objects.filter(id=key).first())

    def add(self, item: Any) -> None:
        self.model(**{k: getattr(item, k) for k in self.names}).save(force_insert=True)

    def save(self, item: Any) -> None:
        self.model.objects.filter(id=item.id).update(**{k: getattr(item, k) for k in self.names if k != "id"})


class Customers(_Table):
    model, entity = m.Customer, e.Customer

    def locked(self, customer_id: UUID) -> e.Customer | None:
        return self._read(m.Customer.objects.select_for_update().filter(id=customer_id).first())

    def of_person_in(self, container_id: UUID, person_id: UUID) -> e.Customer | None:
        return self._read(m.Customer.objects.filter(container_id=container_id, person_id=person_id).first())

    def _page(self, rows: Any, after: str | None, limit: int) -> list[e.Customer]:
        if after:
            rows = rows.filter(id__gt=after)
        return [self._read(r) for r in rows.order_by("id")[:limit]]

    def of_person(self, person_id: UUID, after: str | None, limit: int) -> list[e.Customer]:
        return self._page(m.Customer.objects.filter(person_id=person_id, closed=False), after, limit)

    def page(self, container_id: UUID, *, search: str, closed: bool, after: str | None, limit: int
             ) -> list[e.Customer]:
        rows = m.Customer.objects.filter(container_id=container_id, closed=closed)
        if search:
            digits = "".join(x for x in search if x.isdigit())
            found = Q(name__icontains=search)
            rows = rows.filter(found | Q(phone__contains=digits) if len(digits) >= 3 else found)
        return self._page(rows, after, limit)

    def owing(self, container_id: UUID, offset: int, limit: int) -> list[e.Customer]:
        rows = m.Customer.objects.filter(container_id=container_id, balance__gt=0).order_by("owing_since", "id")
        return [self._read(r) for r in rows[offset:offset + limit]]

    def totals(self, container_id: UUID) -> dict[str, Any]:
        owes = Q(balance__gt=0)
        near = ExpressionWrapper(F("limit") * e.NEAR_PERCENT / 100, output_field=DecimalField())
        found = m.Customer.objects.filter(container_id=container_id).aggregate(
            owed=Sum("balance", filter=owes), in_advance=Sum("balance", filter=Q(balance__lt=0)),
            owing=Count("id", filter=owes), frozen=Count("id", filter=Q(frozen=True, closed=False)),
            near_limit=Count("id", filter=owes & Q(limit__gt=0, balance__gte=near)))
        return {**found, "owed": found["owed"] or e.ZERO, "in_advance": -(found["in_advance"] or e.ZERO)}


class Movements(_Table):
    model, entity = m.Movement, e.Movement

    def undone(self, movement_id: UUID, by: UUID) -> None:
        m.Movement.objects.filter(id=movement_id).update(undone_by=by)

    def by_source(self, container_id: UUID, source: str, reference: str) -> e.Movement | None:
        return self._read(m.Movement.objects.filter(container_id=container_id, source=source, reference=reference)
                          .first())

    def by_payment(self, payment_id: UUID) -> e.Movement | None:
        return self._read(m.Movement.objects.filter(payment_id=payment_id).first())

    def page(self, customer_id: UUID, before: str | None, limit: int) -> list[e.Movement]:
        rows = m.Movement.objects.filter(customer_id=customer_id)
        if before:
            rows = rows.filter(id__lt=before)
        return [self._read(r) for r in rows.order_by("-id")[:limit]]

    def owing_since(self, customer_id: UUID, balance: Decimal) -> datetime | None:
        # Payments go to the oldest debt first, so what is owed is the newest of what was charged: count back from
        # the newest until it adds up. What was undone never happened.
        rows = m.Movement.objects.filter(customer_id=customer_id, delta__gt=0, undone_by=None, undoes=None)
        added = rows.annotate(so_far=Window(Sum("delta"), order_by=F("id").desc()))
        return added.filter(so_far__gte=balance).order_by("-id").values_list("created_at", flat=True).first()


class Repayments(_Table):
    model, entity = m.Repayment, e.Repayment

    def waiting(self, customer_id: UUID) -> list[e.Repayment]:
        return [self._read(r) for r in m.Repayment.objects.filter(customer_id=customer_id, status=e.WAITING)]


class People:
    def export(self, person: UUID) -> dict[str, Any] | None:
        def at(value: datetime | None) -> str | None:
            return value.isoformat() if value else None

        owes = [{"customer": str(c.id), "place": str(c.container_id), "name": c.name, "phone": c.phone,
                 "email": c.email, "limit": str(c.limit), "balance": str(c.balance), "movements": [
                     {"kind": x.kind, "delta": str(x.delta), "balance": str(x.balance), "note": x.note,
                      "at": at(x.created_at)} for x in c.movements.order_by("id")]}
                for c in m.Customer.objects.filter(person_id=person).order_by("id")]
        did = [{"movement": str(x.id), "place": str(x.container_id), "kind": x.kind, "at": at(x.created_at)}
               for x in m.Movement.objects.filter(created_by=person).order_by("id")]
        return {"owes": owes, "recorded": did} if owes or did else None

    def forget(self, person: UUID) -> int:
        return (m.Customer.objects.filter(person_id=person).update(person_id=None)
                + m.Customer.objects.filter(created_by=person).update(created_by=None)
                + m.Movement.objects.filter(created_by=person).update(created_by=None)
                + m.Repayment.objects.filter(asked_by=person).update(asked_by=None))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.customers = Customers()
        self.movements = Movements()
        self.repayments = Repayments()
        self.people = People()
