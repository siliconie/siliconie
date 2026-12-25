"""How the gateway's records are shown."""
from __future__ import annotations

from typing import Any

from ..domain.entities import Client, Delivery, Transaction


def transaction(t: Transaction, payment: dict[str, Any] | None, *, client: bool = False) -> dict[str, Any]:
    """A transaction with what its payment says. A client sees what it needs; administrators see who asked."""
    out = {"id": t.id, "reference": t.reference, "kind": t.kind, "created_at": t.created_at, "test": t.test}
    if payment:
        out.update({"payment": payment["id"], "status": payment["status"], "amount": payment["amount"],
                    "currency": payment["currency"], "account": payment["account"], "network": payment["network"],
                    "method": payment["method"], "next_url": payment["next_url"], "detail": payment["detail"],
                    "settled_at": payment["settled_at"]})
        if t.kind == "collect":
            out["refunded"] = payment["refunded"]
    else:
        out["status"] = "pending"
    if not client:
        out["client"] = t.client_id
    return out


def for_client(t: Transaction, payment: dict[str, Any] | None) -> dict[str, Any]:
    return transaction(t, payment, client=True)


def delivery(d: Delivery) -> dict[str, Any]:
    return {"id": d.id, "transaction": d.transaction_id, "event": d.event, "status": d.status,
            "attempts": d.attempts, "last_status": d.last_status, "last_error": d.last_error,
            "created_at": d.created_at, "next_at": d.next_at, "delivered_at": d.delivered_at}


def client(c: Client) -> dict[str, Any]:
    return {"service_account": c.account_id, "name": c.name, "permissions": c.permissions, "test": c.test,
            "added_by": c.added_by, "created_at": c.created_at}
