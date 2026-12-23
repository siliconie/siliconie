"""Paid tickets, where payments is installed: the checkout, and hearing how payments settled."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, on, plugin
from siliconie.payments.interface import api as payments

from ..application import booking
from ..application.ports import Checkout

PURPOSE = "events.registration"


@plugin("payments")
class PaymentsCheckout(Checkout):
    def start(self, ctx: Any, amount: Decimal, currency: str, account: str, *, reference: str, description: str,
              method: str, network: str, person: UUID | None, payer: dict[str, str] | None,
              return_url: str) -> dict[str, Any]:
        return payments.collect(ctx, amount, account, purpose=PURPOSE, reference=reference, network=network,
                                currency=currency, description=description, person=person, payer=payer,
                                return_url=return_url, **({"method": method} if method else {}))

    def refund(self, ctx: Any, payment_id: UUID) -> bool:
        try:
            payments.refund(ctx, payment_id, description="Event ticket")
        except Exception:  # the organiser refunds by hand; the registration says so
            return False
        return True


def _reg(event: Any) -> UUID | None:
    if event.purpose != PURPOSE or event.kind != "charge":
        return None
    try:
        return UUID(event.reference)
    except ValueError:
        return None


@on("payments.payment.succeeded")
def payment_succeeded(ctx: Context, event: Any) -> None:
    reg = _reg(event)
    if reg is not None:
        booking.paid(ctx, reg)


@on("payments.payment.failed")
def payment_failed(ctx: Context, event: Any) -> None:
    reg = _reg(event)
    if reg is not None:
        booking.unpaid(ctx, reg)


PLUGINS = [PaymentsCheckout]
LISTENERS = [payment_succeeded, payment_failed]
