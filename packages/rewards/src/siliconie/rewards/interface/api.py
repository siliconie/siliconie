"""For other packages: give points, and read balances.

    from siliconie.rewards.interface import api as rewards

    rewards.award(ctx, place, person, "stars", 50, "Order 1042", key="order:1042")  # once per key
    rewards.balance(place, person, "stars")
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from ..application import points as app
from ..application.ports import refusals, store


def award(ctx: Context, place: UUID, person: UUID, points: str, amount: int, reason: str = "",
          key: str = "") -> dict[str, Any]:
    with refusals():
        x = app.award(ctx, place, person, points, amount, reason, key)
    return {"entry": x.id, "balance": x.balance}


def balance(place: UUID, person: UUID, points: str) -> int:
    with refusals():
        return store().balances.of(app.kind(place, points).id, person)
