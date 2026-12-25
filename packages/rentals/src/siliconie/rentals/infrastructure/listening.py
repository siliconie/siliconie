"""Hearing from billing when a charge's invoice is paid in full."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, on

from ..application import leasing
from ..domain import entities as e


@on("billing.invoice.paid")
def invoice_paid(ctx: Context, event: Any) -> None:
    if event.source_type != e.SOURCE:
        return
    try:
        leasing.invoice_paid(ctx, UUID(event.source_id))
    except ValueError:
        return


LISTENERS = [invoice_paid]
