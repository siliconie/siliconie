"""The Django store."""
from __future__ import annotations

from dataclasses import fields
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.db.models import F, Sum

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from ..domain import pfm as f
from . import models as m


def _record(cls, row) -> Any:
    return cls(**{f.name: getattr(row, f.name) for f in fields(cls)})


def _values(item) -> dict[str, Any]:
    return {f.name: getattr(item, f.name) for f in fields(item) if f.name != "id"}


class Links:
    def add(self, link: e.Link) -> None:
        m.Link.objects.create(id=link.id, **_values(link))

    def get(self, link_id: UUID) -> e.Link | None:
        row = m.Link.objects.filter(id=link_id).first()
        return None if row is None else _record(e.Link, row)

    def by_slug(self, slug: str) -> e.Link | None:
        row = m.Link.objects.filter(slug=slug).first()
        return None if row is None else _record(e.Link, row)

    def save(self, link: e.Link) -> None:
        values = _values(link)
        for counted in ("use_count", "collected"):  # only ``counted`` changes these
            values.pop(counted)
        m.Link.objects.filter(id=link.id).update(**values)

    def counted(self, link_id: UUID, amount: str) -> None:
        m.Link.objects.filter(id=link_id).update(use_count=F("use_count") + 1,
                                                 collected=F("collected") + Decimal(amount))

    def page(self, container_id: UUID, before: str | None, limit: int) -> list[e.Link]:
        rows = m.Link.objects.filter(container_id=container_id)
        if before:
            rows = rows.filter(id__lt=before)
        return [_record(e.Link, r) for r in rows.order_by("-id")[:limit]]


class Payments:
    def add(self, p: e.LinkPayment) -> None:
        m.LinkPayment.objects.create(id=p.id, **_values(p))

    def get(self, payment_id: UUID) -> e.LinkPayment | None:
        row = m.LinkPayment.objects.filter(id=payment_id).first()
        return None if row is None else _record(e.LinkPayment, row)

    def save(self, p: e.LinkPayment) -> None:
        m.LinkPayment.objects.filter(id=p.id).update(**_values(p))

    def by_response(self, response_id: UUID) -> e.LinkPayment | None:
        row = m.LinkPayment.objects.filter(response_id=response_id).first()
        return None if row is None else _record(e.LinkPayment, row)

    def page(self, container_id: UUID, before: str | None, limit: int, *,
             link_id: UUID | None = None) -> list[e.LinkPayment]:
        rows = m.LinkPayment.objects.filter(container_id=container_id)
        if link_id is not None:
            rows = rows.filter(link_id=link_id)
        if before:
            rows = rows.filter(id__lt=before)
        return [_record(e.LinkPayment, r) for r in rows.order_by("-id")[:limit]]


class Requests:
    def add(self, req: f.Request) -> None:
        m.Request.objects.create(id=req.id, **_values(req))

    def get(self, request_id: UUID) -> f.Request | None:
        row = m.Request.objects.filter(id=request_id).first()
        return None if row is None else _record(f.Request, row)

    def locked(self, request_id: UUID) -> f.Request | None:
        row = m.Request.objects.select_for_update().filter(id=request_id).first()
        return None if row is None else _record(f.Request, row)

    def by_slug(self, slug: str) -> f.Request | None:
        row = m.Request.objects.filter(slug=slug).first()
        return None if row is None else _record(f.Request, row)

    def save(self, req: f.Request) -> None:
        m.Request.objects.filter(id=req.id).update(**_values(req))

    def open_count(self, container_id: UUID, person: UUID) -> int:
        return m.Request.objects.filter(container_id=container_id, requester=person, state=f.OPEN).count()

    def shares_of(self, parent_id: UUID) -> list[f.Request]:
        return [_record(f.Request, r) for r in m.Request.objects.filter(parent_id=parent_id).order_by("id")]

    def page(self, before: str | None, limit: int, *, container_id: UUID | None = None,
             requester: UUID | None = None, state: str | None = None) -> list[f.Request]:
        rows = m.Request.objects.all()
        for name, value in (("container_id", container_id), ("requester", requester), ("state", state)):
            if value is not None:
                rows = rows.filter(**{name: value})
        if before:
            rows = rows.filter(id__lt=before)
        return [_record(f.Request, r) for r in rows.order_by("-id")[:limit]]


class Contributions:
    def add(self, c: f.Contribution) -> None:
        m.Contribution.objects.create(id=c.id, **_values(c))

    def get(self, contribution_id: UUID) -> f.Contribution | None:
        row = m.Contribution.objects.filter(id=contribution_id).first()
        return None if row is None else _record(f.Contribution, row)

    def save(self, c: f.Contribution) -> None:
        m.Contribution.objects.filter(id=c.id).update(**_values(c))

    def of_request(self, request_id: UUID) -> list[f.Contribution]:
        rows = m.Contribution.objects.filter(request_id=request_id).order_by("id")
        return [_record(f.Contribution, r) for r in rows[:5000]]

    def reserved(self, request_id: UUID, at) -> Decimal:
        total = m.Contribution.objects.filter(request_id=request_id, status=f.PENDING, reserved_until__gt=at) \
            .aggregate(t=Sum("amount"))["t"]
        return total or Decimal("0")


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.links, self.payments = Links(), Payments()
        self.requests, self.contributions = Requests(), Contributions()
