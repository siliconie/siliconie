"""Wallet's records in Django."""
from __future__ import annotations

from dataclasses import fields
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.db import IntegrityError, transaction
from django.db.models import Sum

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

    def locked(self, key: UUID) -> Any:
        return self._read(self.model.objects.select_for_update().filter(id=key).first())

    def add(self, item: Any) -> None:
        self.model(**{k: getattr(item, k) for k in self.names}).save(force_insert=True)

    def save(self, item: Any) -> None:
        self.model.objects.filter(id=item.id).update(**{k: getattr(item, k) for k in self.names if k != "id"})


class Wallets(_Table):
    model, entity = m.Wallet, e.Wallet

    def of(self, person_id: UUID, currency: str) -> e.Wallet | None:
        return self._read(m.Wallet.objects.filter(person_id=person_id, currency=currency).first())

    def ensure(self, person_id: UUID, currency: str, make: e.Wallet) -> e.Wallet:
        try:
            with transaction.atomic():
                self.add(make)
        except IntegrityError:  # made a moment ago by another request
            pass
        return self.of(person_id, currency)

    def of_person(self, person_id: UUID) -> list[e.Wallet]:
        return [self._read(r) for r in m.Wallet.objects.filter(person_id=person_id).order_by("currency")]


class Movements(_Table):
    model, entity = m.Movement, e.Movement

    def by_payment(self, payment_id: UUID) -> e.Movement | None:
        return self._read(m.Movement.objects.filter(payment_id=payment_id).first())

    def page(self, wallet_id: UUID, before: str | None, limit: int) -> list[e.Movement]:
        rows = m.Movement.objects.filter(wallet_id=wallet_id)
        if before:
            rows = rows.filter(id__lt=before)
        return [self._read(r) for r in rows.order_by("-id")[:limit]]


class TopUps(_Table):
    model, entity = m.TopUp, e.TopUp

    def waiting(self, wallet_id: UUID) -> list[e.TopUp]:
        return [self._read(r) for r in m.TopUp.objects.filter(wallet_id=wallet_id, status=e.WAITING)]

    def waiting_total(self, wallet_id: UUID) -> Decimal:
        found = m.TopUp.objects.filter(wallet_id=wallet_id, status=e.WAITING).aggregate(s=Sum("amount"))["s"]
        return found or e.ZERO


class Withdrawals(_Table):
    model, entity = m.Withdrawal, e.Withdrawal


class People:
    def export(self, person: UUID) -> dict[str, Any] | None:
        def at(value: datetime | None) -> str | None:
            return value.isoformat() if value else None

        found = [{"wallet": str(w.id), "currency": w.currency, "status": w.status, "movements": [
            {"kind": x.kind, "amount": str(x.amount), "balance": str(x.balance), "description": x.description,
             "at": at(x.created_at)} for x in w.movements.order_by("id")], "top_ups": [
            {"amount": str(t.amount), "status": t.status, "at": at(t.created_at)} for t in w.topups.order_by("id")],
            "withdrawals": [{"amount": str(x.amount), "phone": x.phone, "status": x.status, "at": at(x.created_at)}
                            for x in w.withdrawals.order_by("id")]}
            for w in m.Wallet.objects.filter(person_id=person).order_by("currency")]
        return {"wallets": found} if found else None


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.wallets = Wallets()
        self.movements = Movements()
        self.topups = TopUps()
        self.withdrawals = Withdrawals()
        self.people = People()
