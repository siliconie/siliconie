"""The Django store."""
from __future__ import annotations

from dataclasses import fields
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.db.models import Count, Max, Sum
from django.db.models.functions import TruncDate

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


def _record(cls, row) -> Any:
    return cls(**{f.name: getattr(row, f.name) for f in fields(cls)})


def _values(item) -> dict[str, Any]:
    return {f.name: getattr(item, f.name) for f in fields(item) if f.name != "id"}


class _Simple:
    """Add, get, lock and save, for a model and its entity."""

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


def _page(rows, before: str | None, limit: int):
    if before:
        rows = rows.filter(id__lt=before)
    return rows.order_by("-id")[:limit]


class Categories(_Simple):
    model, entity = m.Category, e.Category

    def by_code(self, container_id: UUID, code: str) -> e.Category | None:
        row = m.Category.objects.filter(container_id=container_id, code=code).first()
        return None if row is None else _record(e.Category, row)

    def of_place(self, container_id: UUID, archived: bool = False) -> list[e.Category]:
        rows = m.Category.objects.filter(container_id=container_id)
        if not archived:
            rows = rows.filter(status=e.ACTIVE)
        return self._all(rows.order_by("position", "name"))


class Plans(_Simple):
    model, entity = m.Plan, e.Plan

    def by_code(self, container_id: UUID, code: str) -> e.Plan | None:
        row = m.Plan.objects.filter(container_id=container_id, code=code).first()
        return None if row is None else _record(e.Plan, row)

    def of_place(self, container_id: UUID, archived: bool = False) -> list[e.Plan]:
        rows = m.Plan.objects.filter(container_id=container_id)
        if not archived:
            rows = rows.filter(status=e.ACTIVE)
        return self._all(rows.order_by("position", "price", "name"))

    def public(self, container_id: UUID | None, limit: int) -> list[e.Plan]:
        rows = m.Plan.objects.filter(visibility="public", status=e.ACTIVE)
        if container_id is not None:
            rows = rows.filter(container_id=container_id)
        return self._all(rows.order_by("container_id", "position", "price")[:limit])


class Parameters:
    def add(self, p: e.Parameter) -> None:
        m.Parameter.objects.create(id=p.id, **_values(p))

    def save(self, p: e.Parameter) -> None:
        m.Parameter.objects.filter(id=p.id).update(**_values(p))

    def get(self, plan_id: UUID, key: str) -> e.Parameter | None:
        row = m.Parameter.objects.filter(plan_id=plan_id, key=key).first()
        return None if row is None else _record(e.Parameter, row)

    def remove(self, plan_id: UUID, key: str) -> None:
        m.Parameter.objects.filter(plan_id=plan_id, key=key).delete()

    def of_plan(self, plan_id: UUID) -> list[e.Parameter]:
        return [_record(e.Parameter, r) for r in m.Parameter.objects.filter(plan_id=plan_id).order_by("position",
                                                                                                       "key")]


class Subscriptions(_Simple):
    model, entity = m.Subscription, e.Subscription

    def live_for(self, person: UUID, plan_id: UUID) -> e.Subscription | None:
        row = m.Subscription.objects.filter(subscriber=person, plan_id=plan_id, status__in=e.LIVE).first()
        return None if row is None else _record(e.Subscription, row)

    def ever(self, person: UUID, plan_id: UUID) -> bool:
        return m.Subscription.objects.filter(subscriber=person, plan_id=plan_id).exists()

    def of_person(self, person: UUID, container_id: UUID | None = None) -> list[e.Subscription]:
        rows = m.Subscription.objects.filter(subscriber=person)
        if container_id is not None:
            rows = rows.filter(container_id=container_id)
        return self._all(rows.order_by("-id")[:500])

    def page(self, container_id: UUID | None, before: str | None, limit: int, *, plan_id: UUID | None = None,
             status: str | None = None, person: UUID | None = None) -> list[e.Subscription]:
        rows = m.Subscription.objects.all()
        if container_id is not None:
            rows = rows.filter(container_id=container_id)
        if plan_id is not None:
            rows = rows.filter(plan_id=plan_id)
        if status:
            rows = rows.filter(status=status)
        if person is not None:
            rows = rows.filter(subscriber=person)
        return self._all(_page(rows, before, limit))

    def counts(self, container_id: UUID | None) -> dict[UUID, dict[str, int]]:
        rows = m.Subscription.objects.all()
        if container_id is not None:
            rows = rows.filter(container_id=container_id)
        out: dict[UUID, dict[str, int]] = {}
        for r in rows.values("plan_id", "status").annotate(n=Count("id")):
            out.setdefault(r["plan_id"], {})[r["status"]] = r["n"]
        return out

    def past_due(self, container_id: UUID, person: UUID, currency: str) -> list[e.Subscription]:
        return self._all(m.Subscription.objects.filter(container_id=container_id, subscriber=person,
                                                       currency=currency, status=e.PAST_DUE).order_by("id"))


class Usages:
    def add(self, u: e.Usage) -> None:
        m.Usage.objects.create(id=u.id, **_values(u))

    def save(self, u: e.Usage) -> None:
        m.Usage.objects.filter(id=u.id).update(**_values(u))

    def of_subscription(self, subscription_id: UUID) -> list[e.Usage]:
        return [_record(e.Usage, r) for r in m.Usage.objects.filter(subscription_id=subscription_id).order_by("key")]

    def locked(self, subscription_id: UUID, key: str) -> e.Usage | None:
        row = m.Usage.objects.select_for_update().filter(subscription_id=subscription_id, key=key).first()
        return None if row is None else _record(e.Usage, row)


class Credit:
    def balance(self, container_id: UUID, person: UUID, currency: str) -> Decimal:
        row = m.Balance.objects.filter(container_id=container_id, person=person, currency=currency).first()
        return Decimal("0.00") if row is None else row.balance

    def locked(self, container_id: UUID, person: UUID, currency: str) -> Decimal:
        m.Balance.objects.get_or_create(container_id=container_id, person=person, currency=currency)
        return m.Balance.objects.select_for_update().get(container_id=container_id, person=person,
                                                          currency=currency).balance

    def has(self, container_id: UUID, reference: str) -> bool:
        return m.Entry.objects.filter(container_id=container_id, reference=reference).exists()

    def book(self, entry: e.Entry, balance: Decimal) -> None:
        m.Entry.objects.create(id=entry.id, **_values(entry))
        m.Balance.objects.filter(container_id=entry.container_id, person=entry.person,
                                 currency=entry.currency).update(balance=balance)

    def balances_of(self, person: UUID) -> list[tuple[UUID, str, Decimal]]:
        return [(r.container_id, r.currency, r.balance)
                for r in m.Balance.objects.filter(person=person).order_by("container_id", "currency")]

    def entries(self, container_id: UUID | None, before: str | None, limit: int, *, person: UUID | None = None,
                currency: str | None = None, subscription_id: UUID | None = None,
                kind: str | None = None) -> list[e.Entry]:
        rows = m.Entry.objects.all()
        for name, value in (("container_id", container_id), ("person", person), ("currency", currency),
                            ("subscription_id", subscription_id), ("kind", kind)):
            if value is not None:
                rows = rows.filter(**{name: value})
        return [_record(e.Entry, r) for r in _page(rows, before, limit)]

    def _charges(self, container_id: UUID | None, since: datetime | None):
        rows = m.Entry.objects.filter(kind=e.CHARGE)
        if container_id is not None:
            rows = rows.filter(container_id=container_id)
        if since is not None:
            rows = rows.filter(created_at__gte=since)
        return rows

    def charged(self, container_id: UUID | None, since: datetime | None = None) -> list[tuple[UUID, str, Decimal,
                                                                                                int]]:
        rows = self._charges(container_id, since).values("plan_id", "currency").annotate(
            total=Sum("amount"), n=Count("id"))
        return [(r["plan_id"], r["currency"], -r["total"], r["n"]) for r in rows]

    def charged_daily(self, container_id: UUID, since: datetime) -> list[tuple[str, str, Decimal]]:
        rows = self._charges(container_id, since).annotate(day=TruncDate("created_at")).values(
            "day", "currency").annotate(total=Sum("amount")).order_by("day", "currency")
        return [(r["day"].isoformat(), r["currency"], -r["total"]) for r in rows]

    def subscription_totals(self, subscription_ids: list[UUID]) -> dict[UUID, tuple[Decimal, int, datetime | None]]:
        rows = m.Entry.objects.filter(kind=e.CHARGE, subscription_id__in=subscription_ids).values(
            "subscription_id").annotate(total=Sum("amount"), n=Count("id"), last=Max("created_at"))
        return {r["subscription_id"]: (-r["total"], r["n"], r["last"]) for r in rows}


class Checkouts(_Simple):
    model, entity = m.Checkout, e.Checkout

    def waiting_for(self, subscription_id: UUID) -> e.Checkout | None:
        row = m.Checkout.objects.filter(subscription_id=subscription_id, kind=e.RENEWAL, state=e.WAITING).first()
        return None if row is None else _record(e.Checkout, row)


class Actions:
    def add(self, a: e.Action) -> None:
        m.Action.objects.create(id=a.id, **_values(a))

    def of_subscription(self, subscription_id: UUID) -> list[e.Action]:
        return [_record(e.Action, r)
                for r in m.Action.objects.filter(subscription_id=subscription_id).order_by("-id")[:200]]


class Codes(_Simple):
    model, entity = m.Code, e.Code

    def by_code(self, code: str) -> e.Code | None:
        row = m.Code.objects.filter(code=code).first()
        return None if row is None else _record(e.Code, row)

    def of_place(self, container_id: UUID, before: str | None, limit: int) -> list[e.Code]:
        return self._all(_page(m.Code.objects.filter(container_id=container_id), before, limit))


class Redemptions:
    def add(self, r: e.Redemption) -> None:
        m.Redemption.objects.create(id=r.id, **_values(r))

    def find(self, code_id: UUID, person: UUID) -> e.Redemption | None:
        row = m.Redemption.objects.filter(code_id=code_id, person=person).first()
        return None if row is None else _record(e.Redemption, row)


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.categories, self.plans, self.parameters = Categories(), Plans(), Parameters()
        self.subscriptions, self.usages, self.credit = Subscriptions(), Usages(), Credit()
        self.checkouts, self.actions, self.codes, self.redemptions = Checkouts(), Actions(), Codes(), Redemptions()
