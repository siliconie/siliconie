"""Pos's records in Django."""
from __future__ import annotations

from dataclasses import fields
from datetime import datetime
from typing import Any
from uuid import UUID

from django.db import connection
from django.db.models import Count, Max, Q, Sum
from django.db.models.functions import TruncDate

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m

NAMES = [f.name for f in fields(e.Sale)]


def _read(r: Any) -> e.Sale | None:
    return e.Sale(**{k: getattr(r, k) for k in NAMES}) if r is not None else None


class Sales:
    def get(self, sale_id: UUID) -> e.Sale | None:
        return _read(m.Sale.objects.filter(id=sale_id).first())

    def locked(self, sale_id: UUID) -> e.Sale | None:
        return _read(m.Sale.objects.select_for_update().filter(id=sale_id).first())

    def add(self, s: e.Sale) -> None:
        # One receipt number after another per place: two tills wait for each other here, only for this moment.
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", [f"pos.number:{s.container_id}"])
        s.number = (m.Sale.objects.filter(container_id=s.container_id).aggregate(n=Max("number"))["n"] or 0) + 1
        m.Sale(**{k: getattr(s, k) for k in NAMES}).save(force_insert=True)

    def save(self, s: e.Sale) -> None:
        m.Sale.objects.filter(id=s.id).update(**{k: getattr(s, k) for k in NAMES if k != "id"})

    def hold(self, container_id: UUID, reference: str) -> None:
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                           [f"pos.sale:{container_id}:{reference}"])

    def by_reference(self, container_id: UUID, reference: str) -> e.Sale | None:
        return _read(m.Sale.objects.filter(container_id=container_id, reference=reference).first())

    def by_payment(self, payment_id: UUID) -> e.Sale | None:
        return _read(m.Sale.objects.filter(payment_id=payment_id).first())

    def page(self, container_id: UUID, *, status: str, method: str, cashier: UUID | None, since: datetime | None,
             after: str | None, limit: int) -> list[e.Sale]:
        rows = m.Sale.objects.filter(container_id=container_id)
        if status:
            rows = rows.filter(status=status)
        if method:
            rows = rows.filter(method=method)
        if cashier is not None:
            rows = rows.filter(created_by=cashier)
        if since is not None:
            rows = rows.filter(Q(updated_at__gte=since) | Q(created_at__gte=since))
        if after:
            rows = rows.filter(id__gt=after)
        return [_read(r) for r in rows.order_by("id")[:limit]]

    def summary(self, container_id: UUID, start: datetime, end: datetime, zone: str) -> list[dict[str, Any]]:
        rows = m.Sale.objects.filter(container_id=container_id, sold_at__gte=start, sold_at__lt=end,
                                     status__in=[e.DONE, e.VOIDED])
        return list(rows.annotate(day=TruncDate("sold_at", tzinfo=_zone(zone)))
                    .values("day", "created_by", "method", "status")
                    .annotate(count=Count("id"), total=Sum("total")).order_by("day", "method"))


def _zone(name: str) -> Any:
    from zoneinfo import ZoneInfo

    return ZoneInfo(name)


class People:
    def export(self, person: UUID) -> dict[str, Any] | None:
        def at(value: datetime | None) -> str | None:
            return value.isoformat() if value else None

        sold = [{"sale": str(s.id), "place": str(s.container_id), "number": s.number, "total": str(s.total),
                 "currency": s.currency, "at": at(s.sold_at)}
                for s in m.Sale.objects.filter(created_by=person).order_by("id")]
        voided = [{"sale": str(s.id), "place": str(s.container_id), "reason": s.void_reason, "at": at(s.voided_at)}
                  for s in m.Sale.objects.filter(voided_by=person).order_by("id")]
        return {"sold": sold, "voided": voided} if sold or voided else None

    def forget(self, person: UUID) -> int:
        return (m.Sale.objects.filter(created_by=person).update(created_by=None)
                + m.Sale.objects.filter(voided_by=person).update(voided_by=None))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.sales = Sales()
        self.people = People()
