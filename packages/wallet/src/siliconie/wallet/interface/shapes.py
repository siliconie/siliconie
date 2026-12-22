"""How wallet's records are shown in answers. Amounts are decimals written as text, such as "2000.00"."""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from ..domain import entities as e

CENT = Decimal("0.01")


def money(value: Any) -> str:
    return str(Decimal(value).quantize(CENT))


def wallet(w: e.Wallet, balance: Decimal) -> dict[str, Any]:
    return {"id": w.id, "currency": w.currency, "balance": money(balance), "status": w.status,
            "frozen_reason": w.frozen_reason, "created_at": w.created_at}


def movement(m: e.Movement) -> dict[str, Any]:
    return {"id": m.id, "kind": m.kind, "amount": money(m.amount), "balance": money(m.balance),
            "payment": m.payment_id, "place": m.place_id, "person": m.other_person_id, "description": m.description,
            "created_at": m.created_at}


def top_up(t: e.TopUp) -> dict[str, Any]:
    return {"id": t.id, "wallet": t.wallet_id, "amount": money(t.amount), "status": t.status,
            "credited": money(t.credited), "payment": t.payment_id, "failure": t.failure,
            "created_at": t.created_at}


def withdrawal(w: e.Withdrawal) -> dict[str, Any]:
    return {"id": w.id, "wallet": w.wallet_id, "amount": money(w.amount), "phone": w.phone, "status": w.status,
            "received": money(w.received), "payment": w.payment_id, "failure": w.failure,
            "created_at": w.created_at}
