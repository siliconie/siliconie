"""A place's payments (the ``manage`` audience): see them, ask for money, send it, give it back; and the internal
operation that checks with a provider."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Invalid, Page, command, page_of, query

from ..application import payments
from ..domain.entities import CHARGE, EXPIRED, FAILED, MOBILE_MONEY, PAYOUT, SUCCEEDED
from ..domain.entities import REFUND as REFUND_KIND
from . import shapes

MANAGE = ["manage"]
READ = "payments.place.read"
COLLECT = "payments.collect"
PAY_OUT = "payments.pay_out"
REFUND = "payments.refund"
BALANCE = "payments.balance.read"
PERMISSIONS = [READ, COLLECT, PAY_OUT, REFUND, BALANCE]
LIMITS = "payments.limits"  # to choose the providers and currency a place uses
INTERNAL = ["payments.payment.check"]


@dataclass
class Listing(Page):
    kind: str | None = None  # charge, payout or refund
    status: str | None = None
    purpose: str | None = None
    reference: str | None = None
    test: bool = False  # the test payments instead of the real ones


@query("payments.place.list", permission=READ, audiences=MANAGE)
def listing(ctx: Context, data: Listing) -> dict[str, Any]:
    """Every payment here, newest first: the real ones, or with ``test`` the test ones."""
    return page_of(ctx, lambda before, limit: payments.page(
        ctx, before, limit, kind=data.kind, status=data.status, purpose=data.purpose, reference=data.reference,
        test=data.test),
        data, shapes.payment)


@dataclass
class One:
    id: UUID


@query("payments.place.show", permission=READ, audiences=MANAGE)
def show(ctx: Context, data: One) -> dict[str, Any]:
    """A payment here, with how much of it may still be given back and the refunds made from it."""
    p = payments.get(ctx, data.id)
    from ..application.ports import store

    return {**shapes.payment(p, payments.refundable(ctx, p)),
            "refunds": [shapes.payment(r) for r in store().payments.refunds_of(p.id)]}


@dataclass
class Collect:
    amount: str  # such as "2000" or "2000.50"
    account: str  # the payer's phone number, or account number; for a card, their email
    method: str = MOBILE_MONEY
    network: str = ""  # such as "Airtel"
    currency: str = ""  # empty: this place's currency
    description: str = ""
    reference: str = ""
    payer: dict = field(default_factory=dict)  # for a card: name, email, phone, address, city, region, postcode
    return_url: str = ""  # where a card checkout sends the payer back to
    test: bool = False  # a test payment: no money moves


@command("payments.place.collect", permission=COLLECT, audiences=MANAGE)
def collect(ctx: Context, data: Collect) -> dict[str, Any]:
    """Ask someone to pay this place: they confirm on their phone, or, for a card, pay on the provider's page at
    the answer's ``next_url``. The payment waits as ``sent`` until they do."""
    return shapes.payment(payments.collect(ctx, data.amount, data.account, method=data.method,
                                           currency=data.currency, network=data.network,
                                           description=data.description, reference=data.reference,
                                           payer=data.payer, return_url=data.return_url, test=data.test))


@dataclass
class PayOut:
    amount: str
    account: str
    name: str = ""  # the payee's name
    method: str = MOBILE_MONEY
    network: str = ""
    currency: str = ""
    description: str = ""
    reference: str = ""
    test: bool = False  # a test payout: no money moves


@command("payments.place.pay_out", permission=PAY_OUT, audiences=MANAGE)
def pay_out(ctx: Context, data: PayOut) -> dict[str, Any]:
    """Send money from this place to someone."""
    return shapes.payment(payments.pay_out(ctx, data.amount, data.account, method=data.method,
                                           currency=data.currency, network=data.network, name=data.name,
                                           description=data.description, reference=data.reference,
                                           test=data.test))


@dataclass
class GiveBack:
    id: UUID  # the charge
    amount: str = ""  # empty: all that is left
    description: str = ""


@command("payments.place.refund", permission=REFUND, audiences=MANAGE)
def refund(ctx: Context, data: GiveBack) -> dict[str, Any]:
    """Give back part or all of a payment this place took."""
    return shapes.payment(payments.refund(ctx, data.id, data.amount or None, data.description))


@command("payments.place.check", permission=READ, audiences=MANAGE)
def check_now(ctx: Context, data: One) -> dict[str, Any]:
    """Ask the provider now what became of a payment that is waiting or expired."""
    payments.get(ctx, data.id)
    return shapes.payment(payments.check(ctx, data.id, again=False))


@command("payments.payment.check", permission="payments.payment.check", internal=True)
def check(ctx: Context, data: One) -> dict[str, Any]:
    """Ask the provider what became of a payment still waiting for its answer."""
    p = payments.check(ctx, data.id)
    return {"status": p.status if p else None}


@query("payments.balance.show", permission=BALANCE, audiences=MANAGE)
def balance(ctx: Context) -> dict[str, Any]:
    """What the platform holds for this place, in each currency, and whether it holds the place's money now."""
    from ..application import ledger

    return {"held": ledger.in_custody(ctx.container.id),
            "items": [shapes.balance(a) for a in ledger.balances(ctx.container.id)]}


@dataclass
class Statement(Page):
    currency: str = ""  # empty: this place's currency


@query("payments.balance.statement", permission=BALANCE, audiences=MANAGE)
def statement(ctx: Context, data: Statement) -> dict[str, Any]:
    """This place's balance, line by line, newest first."""
    from ..application import ledger
    from ..application.ports import store
    from ..domain.ledger import held_key

    found = store().ledger.account(held_key(ctx.container.id, payments.currency_of(ctx, data.currency.upper())))
    if found is None:
        return {"items": [], "next": None}
    return page_of(ctx, lambda before, limit: ledger.statement(found.id, before, limit), data,
                   shapes.statement_line)


@dataclass
class Quote:
    amount: str
    direction: str = "payout"  # collect or payout
    method: str = MOBILE_MONEY
    network: str = ""
    currency: str = ""  # empty: this place's currency


@query("payments.fee.quote", permission=BALANCE, audiences=MANAGE)
def quote(ctx: Context, data: Quote) -> dict[str, Any]:
    """What moving an amount would cost now: the fee, and what is left (what arrives, for a payout; what this place
    is credited, for a collection)."""
    from ..application import fees

    return fees.quote(ctx, data.direction, data.amount, method=data.method,
                      currency=payments.currency_of(ctx, data.currency), network=data.network)


@dataclass
class Totals:
    since: datetime  # the start of the period, such as the start of today where the place is
    until: datetime | None = None  # its end; now when not given
    test: bool = False  # the test payments instead of the real ones


@query("payments.place.totals", permission=READ, audiences=MANAGE)
def totals(ctx: Context, data: Totals) -> dict[str, Any]:
    """What came in and went out here over a period, at most a year, in each currency: money in (charges that
    succeeded), money out (payouts not failed or expired, so those on their way count) and given back, with how
    many of each and the fees. Every payment of the period counts, however many there are."""
    from ..application.ports import store

    until = data.until or ctx.now
    if until <= data.since:
        raise Invalid(fields={"until": "before_since"})
    if until - data.since > timedelta(days=366):
        raise Invalid(fields={"since": "at_most_a_year"})
    out: dict[str, dict[str, Any]] = {}
    for r in store().payments.place_totals(ctx.container.id, data.since, until, data.test):
        c = out.setdefault(r["currency"], {"currency": r["currency"], "in": Decimal("0"), "in_count": 0,
                                           "out": Decimal("0"), "out_count": 0, "refunded": Decimal("0"),
                                           "refund_count": 0, "fees": Decimal("0"), "failed_count": 0})
        amount, ok = r["amount"] or Decimal("0"), r["status"] == SUCCEEDED
        if r["status"] in (FAILED, EXPIRED):
            c["failed_count"] += r["count"]
            continue
        if r["kind"] == CHARGE and ok:
            c["in"] += amount
            c["in_count"] += r["count"]
        elif r["kind"] == PAYOUT:
            c["out"] += amount
            c["out_count"] += r["count"]
        elif r["kind"] == REFUND_KIND:
            c["refunded"] += amount
            c["refund_count"] += r["count"]
        if ok:
            c["fees"] += r["fee"] or Decimal("0")
    shown = [{k: str(v) if isinstance(v, Decimal) else v for k, v in c.items()} for c in out.values()]
    return {"since": data.since, "until": until, "items": shown}


@query("payments.place.live", permission=READ, audiences=MANAGE)
def live(ctx: Context) -> dict[str, Any]:
    """Whether this place may take and send real money now, or only test payments (see payments.gate); and
    whether test payments can be taken here."""
    from ..application import routing
    from ..application.ports import gates

    return {"charges": all(g.allows(ctx, "charge") for g in gates()),
            "payouts": all(g.allows(ctx, "payout") for g in gates()), "sandbox": routing.sandbox_on(ctx)}


OPERATIONS = [listing, show, collect, pay_out, refund, check_now, check, balance, statement, quote, totals, live]
