"""Paying net pay out, where payments is installed: through whichever provider the place's rules choose for
payroll, and hearing how each payout ended."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, on, plugin
from siliconie.payments.interface import api as payments

from ..application import payouts
from ..application.ports import Payouts

PURPOSE = "payroll.payslip"


@plugin("payments")
class PaymentsPayouts(Payouts):
    def start(self, ctx: Any, amount: Decimal, currency: str, account: str, *, method: str, network: str,
              name: str, reference: str, description: str, person: UUID) -> dict[str, Any]:
        return payments.pay_out(ctx, amount, account, purpose=PURPOSE, reference=reference, network=network,
                                name=name, method=method, currency=currency, description=description,
                                person=person)


def _slip(event: Any) -> UUID | None:
    if event.purpose != PURPOSE or event.kind != "payout":
        return None
    try:
        return UUID(event.reference)
    except ValueError:
        return None


@on("payments.payment.succeeded")
def payout_succeeded(ctx: Context, event: Any) -> None:
    slip = _slip(event)
    if slip is not None:
        payouts.settled(ctx, slip, True, event.payment)


@on("payments.payment.failed")
def payout_failed(ctx: Context, event: Any) -> None:
    slip = _slip(event)
    if slip is not None:
        payouts.settled(ctx, slip, False, event.payment)


PLUGINS = [PaymentsPayouts]
LISTENERS = [payout_succeeded, payout_failed]
