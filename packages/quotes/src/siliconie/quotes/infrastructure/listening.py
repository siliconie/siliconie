"""Hearing from billing when a quote's deposit or balance is paid in full."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, on

from ..application import quoting
from ..domain import entities as e


@on("billing.invoice.paid")
def invoice_paid(ctx: Context, event: Any) -> None:
    if event.source_type == e.SOURCE:
        quoting.invoice_paid(ctx, str(event.source_id))


LISTENERS = [invoice_paid]
