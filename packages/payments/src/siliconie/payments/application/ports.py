"""Payments' ports: the record store, the provider contract other packages implement to move money, and small
helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, ClassVar
from uuid import UUID

from siliconie.kernel import Contract, Incoming, Invalid, Mode, contract, registry

from ..domain.entities import SENT
from ..domain.errors import Rejected
from ..domain.repositories import Fees, Ledger, Payments, SavedMethods


@contract
class Store(Contract):
    """Where payments keep their records."""

    name = "payments.store"
    mode = Mode.ONE

    payments: Payments
    ledger: Ledger
    fees: Fees
    saved: SavedMethods


@dataclass(frozen=True)
class Charge:
    """Money to take from someone: the provider asks them to confirm, such as by a prompt on their phone."""

    id: str  # payments' own id for it (32 hex digits): send it to the provider as your reference
    amount: Decimal
    currency: str
    method: str
    account: str  # the payer's phone number or account number; for a card, their email or phone number
    network: str = ""  # such as "Airtel"; empty when the provider can tell from the number
    description: str = ""
    # What the payer told about themselves, for a provider whose page needs it (a card's billing address):
    # name, email, phone, address, city, region, postcode, country. Passed on, never kept.
    payer: dict[str, str] = field(default_factory=dict)
    return_url: str = ""  # where the provider's page sends the payer back to, when it has one
    person: UUID | None = None  # the person paying, when the package that asked knows them


@dataclass(frozen=True)
class Payout:
    """Money to send to someone."""

    id: str
    amount: Decimal
    currency: str
    method: str
    account: str
    network: str = ""
    name: str = ""  # the payee's name, which some services check against the account
    description: str = ""


@dataclass(frozen=True)
class Refund:
    """Money to give back from a charge, for a provider that can refund it itself."""

    id: str
    charge_id: str  # payments' id of the charge
    charge_ref: str  # the provider's id of the charge
    amount: Decimal
    currency: str
    account: str
    network: str = ""
    description: str = ""


@dataclass(frozen=True)
class Check:
    """A payment whose answer is awaited, for a provider to look up."""

    id: str
    kind: str
    provider_ref: str
    method: str
    network: str = ""
    amount: Decimal = Decimal("0")  # what the payment is for, to compare with what the provider says moved
    currency: str = ""


@dataclass(frozen=True)
class Started:
    """What a provider answers when it takes a payment: its own id for it, and whether the money already moved
    (``succeeded``) or the answer comes later (``sent``)."""

    provider_ref: str = ""
    status: str = SENT
    detail: str = ""
    next_url: str = ""  # the provider's page the payer goes to, to pay there (such as a card checkout)


@dataclass(frozen=True)
class Outcome:
    """What became of a payment, from a provider's answer or callback. Name the payment by payments' ``id`` when
    the provider gives it back, else by ``provider_ref``. A callback the provider cannot check as genuine only
    says something changed: answer it with ``confirmed=False``, and payments ask ``check`` instead."""

    succeeded: bool
    id: str = ""
    provider_ref: str = ""
    detail: str = ""
    confirmed: bool = True


class NotSetUp(Exception):
    """The provider has no credentials here: try another, and do not retry."""


class Declined(Exception):
    """The provider refused the payment for good, such as an unknown number: ``str(exc)`` says why."""


@contract
class Provider(Contract):
    """A way of moving money: a mobile money aggregator, a card processor, a bank's API. A provider package
    implements it and registers it as a plug-in of ``payments.provider``; the payments package finds every
    provider installed, sends each payment to the first one ready that takes its method, currency and network
    (in the order the setting ``payments.providers`` gives, which a place may set for itself), and keeps what
    became of it.

    Read credentials with ``ctx.secret`` and ``ctx.settings``: ``ctx`` is in the place the money is for, so a
    place may use its own account. A provider whose service has a page of its own where the payer pays (such as
    a card checkout) answers ``Started.next_url`` and sends the payer back to ``Charge.return_url``. Raise
    NotSetUp without credentials, Declined for a payment the service will never take, and anything else for a
    failure the person may try again.

    A provider with ``callbacks`` takes its service's answers at ``/hooks/payments.<plugin name>`` in
    ``receive``, after checking they really come from the service; ``ctx`` there is the platform's root, so
    read the settings that check them there. ``check`` looks a payment up when no answer came."""

    name = "payments.provider"
    mode = Mode.EACH

    label: ClassVar[str] = ""
    methods: ClassVar[tuple[str, ...]] = ()  # "mobile_money", "bank", "card"; empty: any
    currencies: ClassVar[tuple[str, ...]] = ()  # such as ("TZS",); empty: any
    networks: ClassVar[tuple[str, ...]] = ()  # such as ("Airtel", "Tigo"); empty: any, or not asked
    payout_methods: ClassVar[tuple[str, ...] | None] = None  # what it sends money by; None: its ``methods``
    banks: ClassVar[tuple[str, ...]] = ()  # for the bank method, the banks it takes, such as ("CRDB",); empty: any
    payouts: ClassVar[bool] = False  # it can send money
    refunds: ClassVar[bool] = False  # it can refund a charge itself; otherwise a refund is a payout
    callbacks: ClassVar[bool] = False  # its service calls back at /hooks/payments.<plugin name>
    # The platform's own money, kept in escrows of payments' ledger, such as people's wallets: ``collect`` answers
    # the escrow's name as ``provider_ref``, and payments takes the charge from that escrow into the place's
    # balance, and gives refunds back to it. Such a provider is ready only where the platform holds the place's
    # money (``api.in_custody``).
    escrow: ClassVar[bool] = False
    # It moves no money, such as testpay: it carries test payments (``test=True``), and only those, wherever the
    # place has test payments on (``payments.sandbox``). It carries real ones only where ``ready`` says so.
    sandbox: ClassVar[bool] = False
    # Set up by the platform: its credentials, kept on the platform, also serve a place that stands on its own
    # and has none of its own (see routing.setup_context). Off for a provider whose readiness is the place's own.
    platform_setup: ClassVar[bool] = False
    # What a card payment needs from the payer beyond an email and a name, such as ("phone", "address", "city"),
    # so a pay page asks for them only when this provider carries the card.
    card_fields: ClassVar[tuple[str, ...]] = ()

    def ready(self, ctx: Any) -> bool:
        """Whether it has what it needs to move money here."""
        return True

    def ready_for(self, ctx: Any, method: str) -> bool:
        """Whether it moves money by this method here, such as cards only once a place has them turned on."""
        return self.ready(ctx)

    def collect(self, ctx: Any, charge: Charge) -> Started:
        raise NotImplementedError

    def pay_out(self, ctx: Any, payout: Payout) -> Started:
        raise NotImplementedError

    def refund(self, ctx: Any, refund: Refund) -> Started:
        raise NotImplementedError

    def check(self, ctx: Any, payment: Check) -> Outcome | None:
        """What became of a payment, or None when the service cannot tell yet."""
        return None

    def receive(self, ctx: Any, incoming: Incoming) -> list[Outcome]:
        """The answers in a callback, once checked. Raise NotSetUp when it cannot be checked."""
        return []


@contract
class Gate(Contract):
    """Whether a place may move real money now, such as only once it is verified. Every gate installed is asked
    before a real charge or payout (not a refund, nor a test payment); one that says no refuses it."""

    name = "payments.gate"
    mode = Mode.EACH

    def allows(self, ctx: Any, kind: str) -> bool:
        """May the place in ``ctx`` take (``charge``) or send (``payout``) real money now?"""
        return True


def gates() -> list[Gate]:
    return list(registry.active("payments.gate"))


def store() -> Store:
    return registry.one("payments.store")


def providers() -> dict[str, Provider]:
    """The providers installed, by plug-in name, in the order they are installed."""
    return {p.plugin: p for p in registry.active("payments.provider")}


def now() -> datetime:
    return datetime.now(timezone.utc)


@contextmanager
def refusals() -> Iterator[None]:
    """Turn the domain's refusals into the kernel's errors."""
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields={exc.field: exc.code}) from None
