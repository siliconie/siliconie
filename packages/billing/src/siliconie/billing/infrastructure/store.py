"""The Django store."""
from __future__ import annotations

from dataclasses import fields
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.db.models import Q, Sum

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


def _record(cls, row) -> Any:
    return cls(**{f.name: getattr(row, f.name) for f in fields(cls)})


def _values(item) -> dict[str, Any]:
    return {f.name: getattr(item, f.name) for f in fields(item) if f.name != "id"}


def _page(rows, before: str | None, limit: int):
    if before:
        rows = rows.filter(id__lt=before)
    return rows.order_by("-id")[:limit]


class _Simple:
    model: Any
    entity: Any

    def add(self, item) -> None:
        self.model.objects.create(id=item.id, **_values(item))

    def get(self, item_id: UUID):
        row = self.model.objects.filter(id=item_id).first()
        return None if row is None else _record(self.entity, row)

    def locked(self, item_id: UUID):
        row = self.model.objects.select_for_update().filter(id=item_id).first()
        return None if row is None else _record(self.entity, row)

    def save(self, item) -> None:
        self.model.objects.filter(id=item.id).update(**_values(item))

    def _all(self, rows) -> list:
        return [_record(self.entity, r) for r in rows]


class Invoices(_Simple):
    model, entity = m.Invoice, e.Invoice

    def delete(self, invoice_id: UUID) -> None:
        m.Instalment.objects.filter(invoice_id=invoice_id).delete()
        m.Invoice.objects.filter(id=invoice_id).delete()

    def by_token(self, token: str) -> e.Invoice | None:
        row = m.Invoice.objects.filter(token=token).first()
        return None if row is None else _record(e.Invoice, row)

    def page(self, container_id: UUID, before: str | None, limit: int, *, status: str = "",
             customer: UUID | None = None, source_type: str = "", source_id: str = "") -> list[e.Invoice]:
        rows = m.Invoice.objects.filter(container_id=container_id)
        if status:
            rows = rows.filter(status=status)
        if customer is not None:
            rows = rows.filter(customer_id=customer)
        if source_type:
            rows = rows.filter(source_type=source_type)
        if source_id:
            rows = rows.filter(source_id=source_id)
        return self._all(_page(rows, before, limit))

    def of_customer(self, person: UUID, before: str | None, limit: int) -> list[e.Invoice]:
        rows = m.Invoice.objects.filter(customer_id=person).exclude(status=e.DRAFT)
        return self._all(_page(rows, before, limit))

    def of_place(self, place: UUID, before: str | None, limit: int, *, unpaid: bool = False) -> list[e.Invoice]:
        rows = m.Invoice.objects.filter(customer_place=place).exclude(status=e.DRAFT)
        return self._all(_page(rows.filter(status__in=e.OPEN) if unpaid else rows, before, limit))

    def next_number(self, container_id: UUID, year: int) -> int:
        m.Sequence.objects.get_or_create(container_id=container_id, year=year)
        row = m.Sequence.objects.select_for_update().get(container_id=container_id, year=year)
        row.last += 1
        row.save(update_fields=["last"])
        return row.last

    def totals(self, container_id: UUID, today: date) -> dict[str, dict[str, Decimal | int]]:
        out: dict[str, dict[str, Any]] = {}
        rows = m.Invoice.objects.filter(container_id=container_id, status__in=e.OPEN)
        for row in rows.values("id", "currency", "total", "amount_paid", "waived"):
            t = out.setdefault(row["currency"], {"outstanding": Decimal(0), "overdue": Decimal(0), "open": 0})
            t["outstanding"] += max(Decimal(0), row["total"] - row["amount_paid"] - row["waived"])
            t["open"] += 1
        late = (m.Instalment.objects.filter(invoice_id__in=rows.values("id"), due_date__lt=today)
                .exclude(status__in=[e.PAID, e.WAIVED]).values("invoice_id", "amount", "paid"))
        currency = dict(rows.values_list("id", "currency"))
        for row in late:
            t = out[currency[row["invoice_id"]]]
            t["overdue"] += max(Decimal(0), row["amount"] - row["paid"])
        return out

    def all_of(self, person: UUID) -> list[e.Invoice]:
        return self._all(m.Invoice.objects.filter(customer_id=person).order_by("id"))


class Instalments(_Simple):
    model, entity = m.Instalment, e.Instalment

    def of(self, invoice_id: UUID) -> list[e.Instalment]:
        return self._all(m.Instalment.objects.filter(invoice_id=invoice_id).order_by("seq"))

    def replace(self, invoice_id: UUID, items: list[e.Instalment]) -> None:
        m.Instalment.objects.filter(invoice_id=invoice_id).delete()
        for i in items:
            self.add(i)


class Payments(_Simple):
    model, entity = m.Payment, e.Payment

    def of(self, invoice_id: UUID) -> list[e.Payment]:
        return self._all(m.Payment.objects.filter(invoice_id=invoice_id).order_by("created_at", "id"))

    def counted_since(self, container_id: UUID, since: date) -> dict[str, Decimal]:
        rows = (m.Payment.objects.filter(container_id=container_id, status__in=e.COUNTED)
                .filter(Q(received_at__date__gte=since) | Q(received_at__isnull=True, created_at__date__gte=since))
                .values("currency").annotate(total=Sum("amount")))
        return {r["currency"]: r["total"] for r in rows}

    def all_by(self, person: UUID) -> list[e.Payment]:
        return self._all(m.Payment.objects.filter(payer_id=person).order_by("id"))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.invoices, self.instalments, self.payments = Invoices(), Instalments(), Payments()
