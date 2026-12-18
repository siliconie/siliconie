"""Subscriptions to plans, where subscriptions are installed."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from siliconie.kernel import Context, on

from ..application import collecting
from ..domain import entities as e
from .subjects import listing_or


@on("subscriptions.subscription.started")
def started(ctx: Context, event: Any) -> None:
    subject_type, subject_id = listing_or("subscriptions.plan", event.plan)
    try:
        value = Decimal(str(getattr(event, "amount", "") or "0"))
    except InvalidOperation:
        value = None
    collecting.record(e.SUBSCRIBE, subject_type, subject_id, person=event.subscriber, container=event.container,
                      value=value)


LISTENERS = [started]
