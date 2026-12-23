"""How payments are shown in answers. Amounts are decimals written as text, such as "2000.00"."""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from ..domain.entities import Payment
from ..domain.fees import FeeRule
from ..domain.ledger import PROVIDER, TREASURY, Account, Entry, Posting


def payment(p: Payment, refundable: Decimal | None = None) -> dict[str, Any]:
    out = {"id": p.id, "kind": p.kind, "direction": p.direction, "amount": str(p.amount), "currency": p.currency,
           "method": p.method, "network": p.network, "account": p.account, "account_name": p.account_name,
           "status": p.status, "detail": p.detail, "purpose": p.purpose, "reference": p.reference,
           "description": p.description, "refund_of": p.refund_of, "refunded": str(p.refunded), "fee": str(p.fee),
           "provider": p.provider, "person": p.person, "created_by": p.created_by, "created_at": p.created_at,
           "sent_at": p.sent_at, "settled_at": p.settled_at, "next_url": p.next_url if p.open else "",
           "test": p.test}
    if refundable is not None:
        out["refundable"] = str(refundable)
    return out


def fee_rule(r: FeeRule) -> dict[str, Any]:
    return {"id": r.id, "direction": r.direction, "provider": r.provider, "method": r.method,
            "currency": r.currency, "place": r.container_id, "percent": str(r.percent), "flat": str(r.flat),
            "least": None if r.least is None else str(r.least), "most": None if r.most is None else str(r.most),
            "updated_by": r.updated_by, "updated_at": r.updated_at}


def account(a: Account) -> dict[str, Any]:
    out = {"id": a.id, "kind": a.kind, "currency": a.currency, "place": a.container_id, "provider": a.provider,
           "balance": str(a.balance), "status": a.status, "created_at": a.created_at}
    if a.kind in (PROVIDER, TREASURY):
        out["holds"] = str(a.holds)
    return out


def balance(a: Account) -> dict[str, Any]:
    """A place's balance with the platform, as the place sees it."""
    return {"account": a.id, "currency": a.currency, "balance": str(a.balance), "status": a.status}


def posting(p: Posting) -> dict[str, Any]:
    return {"id": p.id, "kind": p.kind, "currency": p.currency, "place": p.container_id, "payment": p.payment_id,
            "reverses": p.reverses, "reversed_by": p.reversed_by, "reference": p.reference, "memo": p.memo,
            "created_by": p.created_by, "created_at": p.created_at,
            "lines": [{"account": x.account_id, "amount": str(x.amount), "balance_after": str(x.balance_after)}
                      for x in p.lines]}


def statement_line(entry: Entry) -> dict[str, Any]:
    p, line = entry.posting, entry.line
    return {"id": str(entry.id), "posting": p.id, "kind": p.kind, "amount": str(line.amount),
            "balance_after": str(line.balance_after), "payment": p.payment_id, "reference": p.reference,
            "memo": p.memo, "created_at": p.created_at}
