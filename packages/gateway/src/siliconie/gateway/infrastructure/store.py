"""The Django store and the urllib sender."""
from __future__ import annotations

import urllib.error
import urllib.request
from dataclasses import fields
from typing import Any
from uuid import UUID

from siliconie.kernel import plugin

from ..application.ports import Sender, Sent, Store
from ..domain import entities as e
from . import models as m


def _record(cls, row) -> Any:
    return cls(**{f.name: getattr(row, f.name) for f in fields(cls)})


def _values(item) -> dict[str, Any]:
    return {f.name: getattr(item, f.name) for f in fields(item) if f.name != "id"}


class Clients:
    def get(self, container_id: UUID, account_id: UUID) -> e.Client | None:
        row = m.Client.objects.filter(container_id=container_id, account_id=account_id).first()
        return None if row is None else _record(e.Client, row)

    def put(self, c: e.Client) -> None:
        m.Client.objects.update_or_create(container_id=c.container_id, account_id=c.account_id,
                                          defaults={"name": c.name, "permissions": c.permissions,
                                                    "added_by": c.added_by, "created_at": c.created_at,
                                                    "test": c.test})

    def remove(self, container_id: UUID, account_id: UUID) -> bool:
        return m.Client.objects.filter(container_id=container_id, account_id=account_id).delete()[0] > 0

    def of_place(self, container_id: UUID) -> list[e.Client]:
        return [_record(e.Client, r) for r in m.Client.objects.filter(container_id=container_id).order_by("name")]


class Transactions:
    def add(self, t: e.Transaction) -> None:
        m.Transaction.objects.create(id=t.id, **_values(t))

    def get(self, transaction_id: UUID) -> e.Transaction | None:
        row = m.Transaction.objects.filter(id=transaction_id).first()
        return None if row is None else _record(e.Transaction, row)

    def save(self, t: e.Transaction) -> None:
        m.Transaction.objects.filter(id=t.id).update(**_values(t))

    def by_reference(self, container_id: UUID, client_id: UUID, reference: str) -> e.Transaction | None:
        row = m.Transaction.objects.filter(container_id=container_id, client_id=client_id,
                                           reference=reference).first()
        return None if row is None else _record(e.Transaction, row)

    def by_payment(self, payment_id: UUID) -> e.Transaction | None:
        row = m.Transaction.objects.filter(payment_id=payment_id).first()
        return None if row is None else _record(e.Transaction, row)

    def page(self, container_id: UUID, before: str | None, limit: int, *,
             client_id: UUID | None = None, test: bool | None = None) -> list[e.Transaction]:
        rows = m.Transaction.objects.filter(container_id=container_id)
        if test is not None:
            rows = rows.filter(test=test)
        if client_id is not None:
            rows = rows.filter(client_id=client_id)
        if before:
            rows = rows.filter(id__lt=before)
        return [_record(e.Transaction, r) for r in rows.order_by("-id")[:limit]]


class Deliveries:
    def add(self, d: e.Delivery) -> None:
        m.Delivery.objects.create(id=d.id, **_values(d))

    def get(self, delivery_id: UUID) -> e.Delivery | None:
        row = m.Delivery.objects.filter(id=delivery_id).first()
        return None if row is None else _record(e.Delivery, row)

    def save(self, d: e.Delivery) -> None:
        m.Delivery.objects.filter(id=d.id).update(**_values(d))

    def page(self, container_id: UUID, before: str | None, limit: int, *,
             status: str | None = None) -> list[e.Delivery]:
        rows = m.Delivery.objects.filter(container_id=container_id)
        if status:
            rows = rows.filter(status=status)
        if before:
            rows = rows.filter(id__lt=before)
        return [_record(e.Delivery, r) for r in rows.order_by("-id")[:limit]]


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.clients, self.transactions, self.deliveries = Clients(), Transactions(), Deliveries()


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # a callback is answered where it was sent
        return None


@plugin("urllib", default=True)
class UrllibSender(Sender):
    def post(self, url: str, body: bytes, headers: dict[str, str], timeout: float) -> Sent:
        request = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.build_opener(_NoRedirects).open(request, timeout=timeout) as answer:
                return Sent(answer.status)
        except urllib.error.HTTPError as exc:
            return Sent(exc.code, f"answered {exc.code}")
        except (urllib.error.URLError, OSError, ValueError) as exc:
            return Sent(None, str(getattr(exc, "reason", exc))[:200])
