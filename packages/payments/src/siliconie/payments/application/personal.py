"""What payments hold about a person: the payments they made or received. A place must keep its payments as
records, so erasing a person keeps the amounts and dates, but forgets who and which number."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, on

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any] | None:
    found, kept = store().payments.of_person(person), store().saved.export(person)
    if not found and not kept:
        return None
    return {"saved_methods": kept, "payments": [{"id": p.id, "kind": p.kind, "amount": str(p.amount), "currency": p.currency,
                          "method": p.method, "network": p.network, "account": p.account, "status": p.status,
                          "description": p.description, "place": p.container_id, "created_at": p.created_at,
                          "settled_at": p.settled_at} for p in found]}


def erase(ctx: Context, person: UUID) -> int:
    return store().payments.forget_person(person) + store().saved.forget(person)


@on("identity.account.closed")
def account_closed(ctx: Context, event: Any) -> None:
    erase(ctx, event.person)


LISTENERS = [account_closed]
