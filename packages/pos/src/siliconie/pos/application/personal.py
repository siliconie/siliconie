"""What pos holds about a person: the sales they rang up or voided. A place keeps its sales, so forgetting a person
forgets who did it, not the sales."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, on

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any] | None:
    return store().people.export(person)


def forget(ctx: Context, person: UUID) -> int:
    return store().people.forget(person)


@on("identity.account.closed")
def account_closed(ctx: Context, event: Any) -> None:
    forget(ctx, event.person)


LISTENERS = [account_closed]
