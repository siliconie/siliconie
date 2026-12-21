"""What wallet holds about a person: their wallets, what moved them and their top-ups. A wallet holds the person's
money, so it is never erased: when their account closes, it is frozen for staff to settle with them."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any] | None:
    return store().people.export(person)


def forget(ctx: Context, person: UUID) -> int:
    return 0  # money is not forgotten; see wallets.account_closed
