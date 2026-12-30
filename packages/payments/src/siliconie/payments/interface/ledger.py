"""The ledger for platform staff (the ``platform`` audience): which places' money the platform holds, its
accounts and postings, the float at each provider, transfers, suspense, and the check that the books add up."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Invalid, NotFound, Page, command, page_of, query, registry

from ..application import fees, ledger
from . import shapes

PLATFORM = ["platform"]
READ = "payments.ledger.read"
MANAGE = "payments.ledger.manage"
PERMISSIONS = [READ, MANAGE]


@dataclass
class Custody:
    place: UUID
    held: bool = True


@command("payments.custody.set", permission=MANAGE, audiences=PLATFORM)
def custody_set(ctx: Context, data: Custody) -> dict[str, Any]:
    """Hold a place's money, or stop. While held, what the place takes in is its balance with the platform, and
    what it pays out comes from that balance. Stopping keeps the balance: it is still owed to the place."""
    if registry.one("kernel.container_directory").resolve(data.place) is None:
        raise NotFound(code="place_not_found")
    ledger.set_custody(ctx, data.place, data.held)
    return {"place": data.place, "held": data.held}


@query("payments.custody.list", permission=READ, audiences=PLATFORM)
def custody_list(ctx: Context) -> dict[str, Any]:
    """The places whose money the platform holds."""
    from ..application.ports import store

    return {"items": [{"place": place} for place in store().ledger.custody()]}


@dataclass
class Accounts:
    kind: str | None = None  # held, provider, treasury, suspense or fees
    currency: str | None = None
    place: UUID | None = None
    provider: str | None = None


@query("payments.ledger.accounts", permission=READ, audiences=PLATFORM)
def accounts(ctx: Context, data: Accounts) -> dict[str, Any]:
    """The ledger's accounts and their balances. For a provider or the treasury, ``holds`` is the money it holds
    for the platform: a provider's float."""
    from ..application.ports import store

    found = store().ledger.accounts(kind=data.kind, currency=data.currency, container_id=data.place,
                                    provider=data.provider)
    return {"items": [shapes.account(a) for a in found]}


@dataclass
class Postings(Page):
    account: UUID | None = None
    place: UUID | None = None
    payment: UUID | None = None


@query("payments.ledger.postings", permission=READ, audiences=PLATFORM)
def postings(ctx: Context, data: Postings) -> dict[str, Any]:
    """Postings, newest first, with their lines."""
    from ..application.ports import store

    return page_of(ctx, lambda before, limit: store().ledger.postings(
        before, limit, account_id=data.account, container_id=data.place, payment_id=data.payment), data,
        shapes.posting)


@dataclass
class Statement(Page):
    account: UUID | None = None  # required


@query("payments.ledger.statement", permission=READ, audiences=PLATFORM)
def statement(ctx: Context, data: Statement) -> dict[str, Any]:
    """An account's lines, newest first, with its balance after each."""
    if data.account is None:
        raise Invalid(fields={"account": "required"})
    ledger.account(data.account)
    return page_of(ctx, lambda before, limit: ledger.statement(data.account, before, limit), data,
                   shapes.statement_line)


@dataclass
class Float:
    provider: str
    amount: str
    reference: str  # outside the ledger, such as the deposit slip's number: one posting per reference
    currency: str = "TZS"
    memo: str = ""


@command("payments.float.fund", permission=MANAGE, audiences=PLATFORM)
def float_fund(ctx: Context, data: Float) -> dict[str, Any]:
    """Record money the platform put into its account at a provider, so payouts can draw on it."""
    return shapes.posting(ledger.fund(ctx, data.provider, data.currency, data.amount, data.reference, data.memo))


@command("payments.float.withdraw", permission=MANAGE, audiences=PLATFORM)
def float_withdraw(ctx: Context, data: Float) -> dict[str, Any]:
    """Record money the platform took out of its account at a provider, such as a settlement to its bank."""
    return shapes.posting(ledger.withdraw(ctx, data.provider, data.currency, data.amount, data.reference,
                                          data.memo))


@dataclass
class Move:
    source: str  # the provider the float leaves
    target: str
    amount: str
    reference: str
    currency: str = "TZS"
    memo: str = ""


@command("payments.float.move", permission=MANAGE, audiences=PLATFORM)
def float_move(ctx: Context, data: Move) -> dict[str, Any]:
    """Record float the platform moved from one provider to another."""
    return shapes.posting(ledger.move(ctx, data.source, data.target, data.currency, data.amount, data.reference,
                                      data.memo))


@dataclass
class Transfer:
    source: UUID  # an account: a place's balance, the fees or suspense
    target: UUID
    amount: str
    reference: str
    memo: str = ""


@command("payments.ledger.transfer", permission=MANAGE, audiences=PLATFORM)
def transfer(ctx: Context, data: Transfer) -> dict[str, Any]:
    """Move money between two balances the platform keeps, such as a correction between places."""
    return shapes.posting(ledger.transfer(ctx, data.source, data.target, data.amount, data.reference, data.memo))


@dataclass
class Reverse:
    posting: UUID
    memo: str = ""


@command("payments.ledger.reverse", permission=MANAGE, audiences=PLATFORM)
def reverse(ctx: Context, data: Reverse) -> dict[str, Any]:
    """Undo a posting staff made (float, a transfer, a release) by posting its opposite."""
    return shapes.posting(ledger.reverse(ctx, data.posting, data.memo))


@dataclass
class Adjust:
    place: UUID
    amount: str  # signed: "5000" puts it on the balance, "-5000" takes it off
    reason: str  # why, at least 3 characters: told to the place
    currency: str = "TZS"
    reference: str = ""  # one adjustment per reference; a new one when empty


@command("payments.balance.adjust", permission=MANAGE, audiences=PLATFORM)
def balance_adjust(ctx: Context, data: Adjust) -> dict[str, Any]:
    """Put money on a place's balance or take it off, against the platform's treasury, with a reason. The place
    must be held (in custody); its balance never goes below zero. Its owners can be told through the
    ``payments.balance.adjusted`` event."""
    from ..application.events import BalanceAdjusted
    from siliconie.kernel import new_id

    if registry.one("kernel.container_directory").resolve(data.place) is None:
        raise NotFound(code="place_not_found")
    from decimal import Decimal

    from ..application.ports import store

    reference = data.reference or str(new_id())
    already = store().ledger.posting(f"adjust:{reference}") is not None
    p = ledger.adjust(ctx, data.place, data.currency, data.amount, data.reason, reference)
    account = ledger.held(data.place, p.currency)
    balance = account.balance.quantize(Decimal("0.01"))
    signed = next(line.amount for line in p.lines if line.account_id == account.id).quantize(Decimal("0.01"))
    if not already:  # the same reference again answers the first, and tells no one twice
        ctx.emit(BalanceAdjusted(posting=p.id, container=data.place, amount=str(signed), currency=p.currency,
                                 balance=str(balance), reason=p.memo,
                                 by=ctx.actor.id if ctx.actor.is_a("person") else None))
    return {**shapes.posting(p), "balance": str(balance)}


@dataclass
class Release:
    payment: UUID
    memo: str = ""


@command("payments.suspense.release", permission=MANAGE, audiences=PLATFORM)
def suspense_release(ctx: Context, data: Release) -> dict[str, Any]:
    """Credit a payment held in suspense to its place's balance."""
    return shapes.posting(ledger.release(ctx, data.payment, data.memo))


@dataclass
class Status:
    account: UUID
    status: str  # active, frozen or closed


@command("payments.ledger.account_status", permission=MANAGE, audiences=PLATFORM)
def account_status(ctx: Context, data: Status) -> dict[str, Any]:
    """Freeze an account (nothing in or out), make it active again, or close an empty one for good."""
    return shapes.account(ledger.set_status(ctx, data.account, data.status))


@query("payments.ledger.check", permission=READ, audiences=PLATFORM)
def check(ctx: Context) -> dict[str, Any]:
    """Whether the books add up: every posting to zero, every balance to its lines. It changes nothing."""
    return ledger.check()


@dataclass
class Fees:
    direction: str | None = None  # collect or payout
    place: UUID | None = None  # only this place's own rules


@query("payments.fee.list", permission=READ, audiences=PLATFORM)
def fee_list(ctx: Context, data: Fees) -> dict[str, Any]:
    """The fee rules. The most specific rule that matches a movement sets its fee: a place's own rule first, then a
    provider's, a method's, a currency's. With no rule, moving money is free."""
    from ..application.ports import store

    found = store().fees.all(data.direction)
    if data.place is not None:
        found = [r for r in found if r.container_id == data.place]
    return {"items": [shapes.fee_rule(r) for r in found]}


@dataclass
class FeeRule:
    direction: str  # collect or payout
    provider: str = ""  # such as "azampay"; empty: any
    method: str = ""  # mobile_money, bank or card; empty: any
    currency: str = ""  # empty: any
    place: UUID | None = None  # a place's own rate; empty: everyone
    percent: str = "0"  # "1.5" is 1.5%
    flat: str = "0"  # added to the percentage, such as "500"
    least: str = ""  # the fee is never below this; empty: no floor
    most: str = ""  # nor above this; empty: no cap


@command("payments.fee.set", permission=MANAGE, audiences=PLATFORM)
def fee_set(ctx: Context, data: FeeRule) -> dict[str, Any]:
    """Set what moving money costs. Setting it again for the same direction, provider, method, currency and place
    replaces that rule. Fees apply only to places whose money the platform holds."""
    return shapes.fee_rule(fees.put(ctx, data.direction, provider=data.provider, method=data.method,
                                    currency=data.currency, place=data.place, percent=data.percent,
                                    flat=data.flat, least=data.least, most=data.most))


@dataclass
class OneRule:
    id: UUID


@command("payments.fee.remove", permission=MANAGE, audiences=PLATFORM)
def fee_remove(ctx: Context, data: OneRule) -> dict[str, Any]:
    """Remove a fee rule: a broader rule, or none, applies instead."""
    fees.remove(ctx, data.id)
    return {"removed": data.id}


OPERATIONS = [fee_list, fee_set, fee_remove, custody_set, custody_list, balance_adjust, accounts, postings, statement,
              float_fund, float_withdraw, float_move, transfer, reverse, suspense_release, account_status, check]
