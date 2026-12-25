"""Hearing from billing when a trade's invoice is paid in full."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, on

from ..application import dealing
from ..domain import entities as e


@on("billing.invoice.paid")
def invoice_paid(ctx: Context, event: Any) -> None:
    if event.source_type == e.SOURCE:
        dealing.invoice_paid(ctx, str(event.source_id))
    elif event.source_type == "quotes.quote":  # a trade carried on from a quote uses the quote's invoices
        dealing.quote_invoice_paid(ctx, event.invoice)


LISTENERS = [invoice_paid]
