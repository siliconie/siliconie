"""How payments are shown in answers. Amounts are decimals written as text, such as "2000.00"."""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from ..domain.entities import Payment


def payment(p: Payment, refundable: Decimal | None = None) -> dict[str, Any]:
    out = {"id": p.id, "kind": p.kind, "direction": p.direction, "amount": str(p.amount), "currency": p.currency,
           "method": p.method, "network": p.network, "account": p.account, "account_name": p.account_name,
           "status": p.status, "detail": p.detail, "purpose": p.purpose, "reference": p.reference,
           "description": p.description, "refund_of": p.refund_of, "refunded": str(p.refunded),
           "provider": p.provider, "person": p.person, "created_by": p.created_by, "created_at": p.created_at,
           "sent_at": p.sent_at, "settled_at": p.settled_at}
    if refundable is not None:
        out["refundable"] = str(refundable)
    return out
