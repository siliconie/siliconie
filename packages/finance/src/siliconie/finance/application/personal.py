"""What finance holds about a person: who posted an entry. A place keeps its books, so erasing a person keeps the
entries and forgets who posted them."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, on

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any] | None:
    found = store().entries.of_person(person)
    if not found:
        return None
    return {"entries_posted": [{"id": e.id, "place": e.container_id, "number": e.number, "date": e.date,
                                "memo": e.memo, "total": str(e.total)} for e in found]}


def erase(ctx: Context, person: UUID) -> int:
    return store().entries.forget_person(person)


@on("identity.account.closed")
def account_closed(ctx: Context, event: Any) -> None:
    erase(ctx, event.person)


LISTENERS = [account_closed]
