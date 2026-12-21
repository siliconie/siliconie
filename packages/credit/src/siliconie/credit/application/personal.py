"""What credit holds about a person: the customer records they are linked to, and what they did for a place. A place
keeps its books, so forgetting a person unlinks them and leaves what is owed."""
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
