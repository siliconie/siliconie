"""Payments for platform staff (the ``platform`` audience): the providers installed, every place's payments in one
list, one payment in full, asking a provider again, giving money back for a place, a report of what came and went
and what needs a look, and a small test payment into the platform's own place."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Invalid, NotFound, Page, command, page_of, query, registry

from ..application import payments, routing
from ..domain import rules
from ..domain.entities import CHARGE, EXPIRED, FAILED, MOBILE_MONEY, SUCCEEDED
from . import shapes

PLATFORM = ["platform"]
PROVIDERS = "payments.provider.read"
READ = "payments.platform.read"
MANAGE = "payments.platform.manage"
PERMISSIONS = [PROVIDERS, READ, MANAGE]

WAITING_AFTER = timedelta(minutes=30)  # a payment still open after this long needs a look


@query("payments.provider.list", permission=PROVIDERS, audiences=PLATFORM)
def providers(ctx: Context) -> dict[str, Any]:
    """Every payment provider installed, what it takes, whether it is set up, and the order payments go to them
    (the setting ``payments.providers``)."""
    return routing.overview(ctx)


@dataclass
class Listing(Page):
    place: UUID | None = None
    kind: str | None = None  # charge, payout or refund
    status: str | None = None  # pending, sent, succeeded, failed or expired
    provider: str | None = None
    method: str | None = None
    purpose: str | None = None
    reference: str | None = None


@query("payments.platform.list", permission=READ, audiences=PLATFORM)
def listing(ctx: Context, data: Listing) -> dict[str, Any]:
    """Every place's payments, newest first: money taken in, paid out and given back. Each names its ``place``."""
    from ..application.ports import store

    return page_of(ctx, lambda before, limit: store().payments.page(
        data.place, before, limit, kind=data.kind, status=data.status, provider=data.provider,
        method=data.method, purpose=data.purpose, reference=data.reference), data, _with_place)


def _with_place(p) -> dict[str, Any]:
    return {**shapes.payment(p), "place": p.container_id}


@dataclass
class One:
    id: UUID


def _payment(data: One):
    from ..application.ports import store

    p = store().payments.get(data.id)
    if p is None:
        raise NotFound(code="payment_not_found")
    return p


def _there(ctx: Context, place: UUID) -> Context:
    """This request, acting in ``place``: where a payment belongs."""
    ref = registry.one("kernel.container_directory").resolve(place)
    if ref is None:
        raise NotFound(code="place_not_found")
    return replace(ctx, container=ref)


@query("payments.platform.show", permission=READ, audiences=PLATFORM)
def show(ctx: Context, data: One) -> dict[str, Any]:
    """A payment in full: how much may still be given back, the refunds made from it, the charge it refunds, and
    the ledger postings it made."""
    from ..application.ports import store

    p = _payment(data)
    s = store()
    out = {**_with_place(p), "refunds": [shapes.payment(r) for r in s.payments.refunds_of(p.id)],
           "postings": [shapes.posting(x) for x in s.ledger.postings(None, 20, payment_id=p.id)]}
    if p.kind == CHARGE:
        out["refundable"] = str(payments.refundable(_there(ctx, p.container_id), p))
    return out


@command("payments.platform.check", permission=MANAGE, audiences=PLATFORM)
def check(ctx: Context, data: One) -> dict[str, Any]:
    """Ask the provider now what became of a payment that is waiting or expired."""
    p = _payment(data)
    return _with_place(payments.check(_there(ctx, p.container_id), p.id, again=False) or p)


@dataclass
class GiveBack:
    id: UUID  # the charge
    amount: str = ""  # empty: all that is left
    description: str = ""


@command("payments.platform.refund", permission=MANAGE, audiences=PLATFORM)
def refund(ctx: Context, data: GiveBack) -> dict[str, Any]:
    """Give back part or all of a payment a place took, for the place: the refund is the place's, made by staff."""
    p = _payment(One(data.id))
    there = _there(ctx, p.container_id)
    return _with_place(payments.refund(there, p.id, data.amount or None,
                                       data.description or "Refunded by platform staff"))


@dataclass
class Report:
    days: int = 30  # 1 to 366
    currency: str = ""  # empty: every currency


@query("payments.platform.report", permission=READ, audiences=PLATFORM)
def report(ctx: Context, data: Report) -> dict[str, Any]:
    """What came in and went out over the last ``days``, by day and by kind; and what needs a look: payments still
    waiting after half an hour, and those that failed or expired."""
    from ..application.ports import store

    if not 1 <= data.days <= 366:
        raise Invalid(fields={"days": "between_1_and_366"})
    since = ctx.now - timedelta(days=data.days)
    rows = store().payments.totals(since, data.currency.upper() or None)
    days: dict[tuple[str, str], dict[str, Any]] = {}
    kinds: dict[tuple[str, str], dict[str, Any]] = {}
    for r in rows:
        for bucket, key in ((days, (r["day"].isoformat(), r["currency"])), (kinds, (r["kind"], r["currency"]))):
            b = bucket.setdefault(key, {"count": 0, "succeeded": 0, "failed": 0, "amount": Decimal("0"),
                                        "fees": Decimal("0"), "in": Decimal("0"), "out": Decimal("0")})
            b["count"] += r["count"]
            if r["status"] == SUCCEEDED:
                b["succeeded"] += r["count"]
                b["amount"] += r["amount"] or 0
                b["fees"] += r["fee"] or 0
                b["in" if r["kind"] == CHARGE else "out"] += r["amount"] or 0
            elif r["status"] in (FAILED, EXPIRED):
                b["failed"] += r["count"]

    def money(b: dict[str, Any]) -> dict[str, Any]:
        return {k: str(v) if isinstance(v, Decimal) else v for k, v in b.items()}

    waiting = store().payments.waiting(ctx.now - WAITING_AFTER, 50)
    troubled = sum(r["count"] for r in rows if r["status"] in (FAILED, EXPIRED))
    return {
        "days": data.days, "since": since,
        "by_day": [{"day": d, "currency": c, **money(b)} for (d, c), b in sorted(days.items())],
        "by_kind": [{"kind": k, "currency": c, **money(b)} for (k, c), b in sorted(kinds.items())],
        "attention": {"waiting": [_with_place(p) for p in waiting], "failed_or_expired": troubled},
    }


@dataclass
class Trial:
    amount: str  # small: this is real money where the provider is live
    account: str  # the payer's phone number
    network: str = ""
    method: str = MOBILE_MONEY


@command("payments.platform.try", permission=MANAGE, audiences=PLATFORM)
def trial(ctx: Context, data: Trial) -> dict[str, Any]:
    """Ask a phone to pay the platform's own place a small amount, to see a provider work end to end. Where the
    provider is live this moves real money, into the platform's place; give it back with
    ``payments.platform.refund``."""
    return _with_place(payments.collect(ctx, data.amount, data.account, method=data.method, network=data.network,
                                        description="Platform payment test", purpose="payments.platform.try"))




# What payments are for, as packages name them: offered when staff write provider rules. Purposes seen in the
# payments themselves are added.
KNOWN_PURPOSES = {
    "paylink": "Payment links", "paylink.payment": "Payment links: paying a link", "paylink.pfm": "Pay For Me",
    "pos": "The till", "pos.sale": "The till: a sale", "billing": "Invoices", "billing.payment": "Invoices: paying one",
    "commerce": "The shop", "gateway": "The API", "gateway.payment": "The API: payments",
    "legacy": "The old API", "legacy.order": "The old API: orders", "wallet": "Wallets",
    "wallet.top_up": "Wallets: topping up", "settlement": "Payouts to businesses",
    "settlement.payout": "Payouts to businesses", "subscriptions": "Subscriptions", "credit": "Credit",
    "credit.repay": "Credit: repaying", "affiliates": "Referral payouts", "form": "Forms",
}


@dataclass
class RulesOf:
    place: UUID | None = None  # a business, for its own rules; empty for the platform's


@query("payments.platform.routes.show", permission=READ, audiences=PLATFORM)
def routes(ctx: Context, data: RulesOf) -> dict[str, Any]:
    """The provider rules: the platform's, and a business's own when ``place`` is given, with what a rule can name
    (purposes, kinds, methods and the providers installed)."""
    from ..application.ports import providers as installed
    from ..application.ports import store

    own: list[dict[str, Any]] = []
    if data.place is not None:
        own, _platform = routing.rules_here(_there(ctx, data.place))
    seen = store().payments.purposes(200)
    purposes = {**KNOWN_PURPOSES, **{p: KNOWN_PURPOSES.get(p, p) for p in seen},
                **{p.split(".")[0]: KNOWN_PURPOSES.get(p.split(".")[0], p.split(".")[0]) for p in seen}}
    return {"platform": routing.platform_rules(), "own": own, "place": data.place,
            "purposes": [{"purpose": k, "label": str(v)} for k, v in sorted(purposes.items())],
            "kinds": list(rules.RULE_KINDS), "methods": list(rules.RULE_METHODS),
            "providers": [{"name": n, "label": str(p.label or n), "methods": list(p.methods)}
                          for n, p in installed().items()]}


@dataclass
class SetRules:
    rules: list = field(default_factory=list)  # [{"purpose", "kind", "method", "providers": [...]}]; empty clears
    place: UUID | None = None  # a business, for its own rules; empty for the platform's


@command("payments.platform.routes.set", permission=MANAGE, audiences=PLATFORM)
def set_routes(ctx: Context, data: SetRules) -> dict[str, Any]:
    """Write the provider rules for the platform, or a business's own rules, which come before the platform's.
    Every provider named must be installed."""
    from ..application.ports import providers as installed

    try:
        clean = rules.check_rules(data.rules)
    except ValueError as exc:
        raise Invalid(fields={"rules": str(exc)}) from None
    unknown = {n for r in clean for n in r["providers"]} - set(installed())
    if unknown:
        raise Invalid(fields={"rules": "rule_provider_unknown"})
    where = _there(ctx, data.place).container if data.place is not None else ctx.container
    if where is None:
        raise NotFound(code="place_not_found")
    routing.write_rules(ctx, where.id, clean)
    return routes(ctx, RulesOf(place=data.place))


OPERATIONS = [providers, listing, show, check, refund, report, trial, routes, set_routes]
