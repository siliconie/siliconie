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

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, NotFound

from ..application import payments, routing
from ..domain.entities import MOBILE_MONEY
from . import shapes


def collect(ctx: Context, amount: Any, account: str, *, purpose: str, reference: str = "", network: str = "",
            method: str = MOBILE_MONEY, currency: str = "", description: str = "",
            person: UUID | None = None, payer: dict[str, str] | None = None,
            return_url: str = "", test: bool = False) -> dict[str, Any]:
    """Ask someone to pay. Answers the payment, usually ``sent``: it settles when they confirm. When it has a
    ``next_url``, send the payer there to pay, such as to a card checkout; ``payer`` (name, email, phone, address,
    city, region, postcode, country) is what such a page may need, and ``return_url`` where it sends them back.
    A ``test`` payment goes to a sandbox provider and moves no money."""
    return shapes.payment(payments.collect(ctx, amount, account, method=method, currency=currency, network=network,
                                           purpose=purpose, reference=reference, description=description,
                                           person=person, payer=payer, return_url=return_url, test=test))


def methods(ctx: Context, currency: str, test: bool = False) -> list[str]:
    """How somebody can pay the place in ``ctx`` now, such as ``["mobile_money", "card"]``; empty when no provider is
    set up for the currency."""
    return routing.methods(ctx, currency, test)


def card_fields(ctx: Context, currency: str, purpose: str = "") -> list[str]:
    """What a card payment for ``purpose`` here needs from the payer beyond an email and a name, such as
    ``["phone", "address", "city"]``: what the provider that would carry it asks for."""
    return routing.card_fields(ctx, currency, purpose)


def live_allowed(ctx: Context, kind: str = "charge") -> bool:
    """Whether the place in ``ctx`` may move real money now, as the installed gates say."""
    from ..application.ports import gates

    return all(g.allows(ctx, kind) for g in gates())


def keep_method(person: UUID, kind: str, account: str, *, network: str = "", provider: str = "", token: str = "",
                label: str = "") -> dict[str, Any]:
    """Keep a way of paying for ``person`` to use next time. Call it only when they asked for it (a box they
    ticked): it is theirs to list and remove with payments.saved.*."""
    from ..application import saved

    return saved.remember(person, kind, account, network=network, provider=provider, token=token, label=label)


def pay_out(ctx: Context, amount: Any, account: str, *, purpose: str, reference: str = "", network: str = "",
            name: str = "", method: str = MOBILE_MONEY, currency: str = "", description: str = "",
            person: UUID | None = None, test: bool = False) -> dict[str, Any]:
    """Send money to someone. A ``test`` payout moves no money."""
    return shapes.payment(payments.pay_out(ctx, amount, account, method=method, currency=currency,
                                           network=network, name=name, purpose=purpose, reference=reference,
                                           description=description, person=person, test=test))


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


def in_custody(place: UUID) -> bool:
    """Whether the platform holds the place's money, so that its payments move balances in payments' ledger."""
    from ..application import ledger

    return ledger.in_custody(place)


def escrow_balance(name: str, currency: str) -> str:
    """What the escrow ``name`` holds, such as "1500.00"; "0.00" for one never used."""
    from ..application import ledger

    return str(ledger.escrow_balance(name, currency).quantize(Decimal("0.01")))


def set_aside(ctx: Context, payment_id: UUID, name: str) -> str:
    """While the platform holds the place's money: set a charge that succeeded aside in the escrow ``name``
    (yours, such as ``paylink.pfm:<id>``), so the place cannot pay it out until you let it go. Answers what was
    set aside, the charge less its fee: "0.00" when the platform does not hold the place's money. Setting a charge
    aside again changes nothing."""
    from ..application import ledger

    return str(ledger.set_aside(ctx, payments.get(ctx, payment_id), name))


def let_go(ctx: Context, name: str, currency: str, amount: Any, tag: str) -> None:
    """Give part of an escrow back to the place's balance. ``tag`` names this release: the same tag again does
    nothing more."""
    from decimal import Decimal

    from ..application import ledger

    ledger.let_go(ctx, name, currency, Decimal(str(amount)), tag)


def put_aside(ctx: Context, name: str, currency: str, amount: Any, tag: str) -> None:
    """Take part of the place's balance into the escrow ``name``, once per ``tag``: the opposite of ``let_go``."""
    from decimal import Decimal

    from ..application import ledger

    ledger.put_aside(ctx, name, currency, Decimal(str(amount)), tag)


def move_aside(ctx: Context, source: str, target: str, currency: str, amount: Any, tag: str) -> None:
    """Move money between two of the place's escrows, once per ``tag``."""
    from decimal import Decimal

    from ..application import ledger

    ledger.move_aside(ctx, source, target, currency, Decimal(str(amount)), tag)


def pay_into(ctx: Context, name: str, currency: str, amount: Any, tag: str, *, into: UUID,
             from_fees: bool = False) -> None:
    """Pay into the escrow ``name`` the place ``into`` keeps, such as a wallet's at the platform's root, out of the
    balance of the place in ``ctx`` or, with ``from_fees``, out of the platform's fees. Once per ``tag``. Raises
    Invalid (``insufficient_balance``) when the source has too little."""
    from decimal import Decimal

    from ..application import ledger

    ledger.pay_into(ctx, name, currency, Decimal(str(amount)), tag, into=into, from_fees=from_fees)


def hold_money_of(ctx: Context, place: UUID, held: bool = True) -> None:
    """Start (or stop) holding the money of ``place``: its payments then land in a balance the platform keeps for
    it. For a package that brings businesses from another system that already held their money."""
    from ..application import ledger

    ledger.set_custody(ctx, place, held)


def open_balance(ctx: Context, place: UUID, provider: str, currency: str, amount: Any, reference: str,
                 memo: str = "") -> str:
    """Give ``place`` a balance it brought from another system, whose money is already at ``provider``. Once per
    ``reference``; ``place`` must be held (``hold_money_of``). Answers the posting's id."""
    from ..application import ledger

    return str(ledger.opening(ctx, place, provider, currency, amount, reference, memo).id)


def restate_balance(ctx: Context, place: UUID, provider: str, currency: str, amount: Any, reference: str,
                    replaces: str, memo: str = "") -> str | None:
    """Bring a balance from another system again, replacing the one opened under ``replaces``: for a move done
    again after it was undone. Answers the new posting's id, or None when the balance is now nothing."""
    from ..application import ledger

    found = ledger.restate(ctx, place, provider, currency, amount, reference, replaces, memo)
    return str(found.id) if found is not None else None


def paid_by_hand(ctx: Context, name: str, currency: str, amount: Any, fee: Any, provider: str, tag: str,
                 memo: str = "") -> str:
    """Money the place in ``ctx`` set aside in the escrow ``name`` was paid out by staff outside the platform,
    such as in ``provider``'s dashboard, keeping ``fee`` for the platform. Once per ``tag``. Answers the posting's
    id. Raises Invalid (``insufficient_balance``) when the escrow holds too little."""
    from ..application import ledger

    return str(ledger.paid_by_hand(ctx, name, currency, amount, fee, provider, tag, memo).id)


def check(ctx: Context, payment_id: UUID) -> dict[str, Any]:
    """Ask the provider now what became of a payment."""
    payments.get(ctx, payment_id)
    return shapes.payment(payments.check(ctx, payment_id, again=False))
