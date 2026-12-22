"""Commissions on the platform's fees, where payments is installed: a referred place's payment that succeeded."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.payments.interface import api as payments

from ..application import fees


@on("payments.payment.succeeded")
def succeeded(ctx: Context, event: Any) -> None:
    with system_context(event.container) as there:
        found = payments.payment(there, event.payment)
        if found and found.get("fee") not in (None, "", "0", "0.00"):
            fees.payment_succeeded(there, event.container, found)


PLUGINS: list[Any] = []
LISTENERS = [succeeded]
