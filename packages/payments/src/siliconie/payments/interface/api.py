"""Payments for other packages. A package takes money for its own records (an invoice, a school fee) with a
``purpose`` it owns and its own ``reference``, checks its own permissions, and listens for
``payments.payment.succeeded`` and ``payments.payment.failed`` to learn what became of it. ``ctx`` is in the
place the money is for. Amounts are decimals, or text such as "2000.50".

    from siliconie.payments.interface import api as payments

    p = payments.collect(ctx, "15000", "+255712345678", network="Airtel", purpose="finance.invoice",
                         reference=str(invoice.id), description="Invoice 42")
    p["status"]  # "sent": the payer confirms on their phone

    @on("payments.payment.succeeded")
    def paid(ctx, event):
        if event.purpose == "finance.invoice": ...
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, NotFound

from ..application import payments
from ..domain.entities import MOBILE_MONEY
from . import shapes


def collect(ctx: Context, amount: Any, account: str, *, purpose: str, reference: str = "", network: str = "",
            method: str = MOBILE_MONEY, currency: str = "", description: str = "",
            person: UUID | None = None) -> dict[str, Any]:
    """Ask someone to pay. Answers the payment, usually ``sent``: it settles when they confirm."""
    return shapes.payment(payments.collect(ctx, amount, account, method=method, currency=currency, network=network,
                                           purpose=purpose, reference=reference, description=description,
                                           person=person))


def pay_out(ctx: Context, amount: Any, account: str, *, purpose: str, reference: str = "", network: str = "",
            name: str = "", method: str = MOBILE_MONEY, currency: str = "", description: str = "",
            person: UUID | None = None) -> dict[str, Any]:
    """Send money to someone."""
    return shapes.payment(payments.pay_out(ctx, amount, account, method=method, currency=currency,
                                           network=network, name=name, purpose=purpose, reference=reference,
                                           description=description, person=person))


def refund(ctx: Context, payment_id: UUID, amount: Any = None, description: str = "") -> dict[str, Any]:
    """Give back part or all of what is left of a charge that succeeded."""
    return shapes.payment(payments.refund(ctx, payment_id, amount, description))


def payment(ctx: Context, payment_id: UUID) -> dict[str, Any] | None:
    """A payment of this place, with how much may still be given back; or None."""
    try:
        p = payments.get(ctx, payment_id)
    except NotFound:
        return None
    return shapes.payment(p, payments.refundable(ctx, p))


def check(ctx: Context, payment_id: UUID) -> dict[str, Any]:
    """Ask the provider now what became of a payment."""
    payments.get(ctx, payment_id)
    return shapes.payment(payments.check(ctx, payment_id, again=False))
