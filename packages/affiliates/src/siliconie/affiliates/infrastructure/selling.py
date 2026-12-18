"""Commissions from commerce's orders, where commerce is installed."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, on

from siliconie.commerce.interface import api as commerce

from ..application import commissions


def _order(order_id: Any) -> dict[str, Any] | None:
    return commerce.order(order_id)


@on("commerce.order.paid")
def paid(ctx: Context, event: Any) -> None:
    found = _order(event.order)
    if found:
        commissions.paid(ctx, found)


@on("commerce.order.cancelled")
def cancelled(ctx: Context, event: Any) -> None:
    found = _order(event.order)
    if found:
        commissions.follow(ctx, found, cancelled=True)


@on("commerce.refund.recorded")
def refunded(ctx: Context, event: Any) -> None:
    found = _order(event.order)
    if found:
        commissions.follow(ctx, found)


LISTENERS = [paid, cancelled, refunded]
