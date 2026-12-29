"""Moving money: take it in (a charge), send it out (a payout), give it back (a refund), and settle each one
when its provider answers.

A payment is recorded first, then handed to its provider. Most providers answer later: the payment waits as
``sent`` until a callback or a check settles it, and a job checks with the provider, less and less often, until
it gives up and marks it ``expired`` (an answer that comes later still settles it). Each payment settles once,
whatever the provider sends; succeeding or failing raises ``payments.payment.succeeded`` or ``…failed``.

A refund gives back part or all of a charge that succeeded, never more than is left. A provider that can refund
does it; otherwise the money goes back as a payout to the account that paid.

When the platform holds the place's money, the ledger follows each payment (see ``ledger``): a payout or refund
is refused before it is sent when the place's balance, or the provider's float, is short. Then fees apply too
(see ``fees``): a charge's comes out of what the place is credited, and a payout's out of what the place asked to
send, so ``amount`` is what is sent and ``fee`` what the platform kept.
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Invalid, NotFound, jobs, new_id

from ..domain import rules
from ..domain.entities import (CHARGE, EXPIRED, FAILED, MOBILE_MONEY, OPEN, PAYOUT, REFUND, SENT, SUCCEEDED,
                               Payment)
from . import fees, ledger, routing
from .events import PaymentFailed, PaymentSucceeded
from .ports import (Charge, Check, Declined, NotSetUp, Outcome, Payout, Refund, Started, gates, now, providers,
                    refusals, store)

log = logging.getLogger("siliconie.payments")

CURRENCY = "payments.currency"
CHECK = "payments.payment.check"
WAIT = {CHARGE: timedelta(hours=1), PAYOUT: timedelta(days=2), REFUND: timedelta(days=2)}
FIRST_CHECK, MOST_BETWEEN = timedelta(minutes=1), timedelta(hours=1)


def currency_of(ctx: Context, given: str = "") -> str:
    return given or str(ctx.settings(CURRENCY) or "TZS")


def _gate(ctx: Context, kind: str) -> None:
    """Real money only where every gate allows it, such as a business that is verified."""
    from siliconie.kernel import Forbidden

    if not all(g.allows(ctx, kind) for g in gates()):
        raise Forbidden(code="live_payments_locked")


def _backed(ctx: Context, provider: Any) -> None:
    """A real payout through a provider the platform set up goes out of the platform's own account. It must draw
    on a balance the platform holds for the place, or the place would send money it never paid in."""
    from siliconie.kernel import Conflict

    if not getattr(provider, "platform_setup", False) or ledger.in_custody(ctx.container.id):
        return
    if routing.own_setup(ctx, provider):
        return  # its own account with the provider: what it sends is its own money
    platform = routing.platform_ref()
    if platform is not None and ctx.container.id == platform.id:
        return  # the platform's own payouts, such as moving its float
    if not ctx.settings("payments.payouts_unheld"):
        raise Conflict(code="payout_needs_custody")


def _person(ctx: Context) -> UUID | None:
    return ctx.actor.id if ctx.actor.is_a("person") else None


def _record(ctx: Context, kind: str, amount: Any, currency: str, method: str, account: str, network: str, *,
            name: str = "", purpose: str = "", reference: str = "", description: str = "",
            person: UUID | None = None, refund_of: UUID | None = None, test: bool = False) -> Payment:
    with refusals():
        method = rules.clean_method(method)
        return Payment(id=new_id(), container_id=ctx.container.id, kind=kind, amount=rules.clean_amount(amount),
                       currency=rules.clean_currency(currency_of(ctx, currency)), method=method,
                       account=rules.clean_account(method, account), network=rules.clean_network(network),
                       account_name=rules.clean_text("name", name, 100), purpose=rules.check_purpose(purpose),
                       reference=rules.clean_text("reference", reference, 100),
                       description=rules.clean_text("description", description, 200), person=person,
                       refund_of=refund_of, created_by=_person(ctx), created_at=now(), test=bool(test))


def collect(ctx: Context, amount: Any, account: str, *, method: str = MOBILE_MONEY, currency: str = "",
            network: str = "", purpose: str = "", reference: str = "", description: str = "",
            person: UUID | None = None, payer: dict[str, str] | None = None, return_url: str = "",
            test: bool = False) -> Payment:
    """Ask someone to pay: their provider asks them to confirm, such as by a prompt on their phone, or answers a
    page of its own to send them to (``next_url``), such as a card checkout. ``payer`` is what they told about
    themselves for such a page; it is passed on, never kept. A ``test`` payment moves no money."""
    with refusals():
        payer, return_url = rules.clean_payer(payer), rules.clean_return_url(return_url)
    p = _record(ctx, CHARGE, amount, currency, method, account, network, purpose=purpose, reference=reference,
                description=description, person=person, test=test)
    if not p.test:
        _gate(ctx, CHARGE)
    p.provider, provider = routing.carrier(ctx, CHARGE, p.method, p.currency, p.network, purpose=p.purpose,
                                           test=p.test)
    p.fee = (Decimal("0.00") if p.test else
             fees.owed(fees.COLLECT, p.provider, p.method, p.currency, p.container_id, p.amount))
    store().payments.add(p)
    at = routing.setup_context(ctx, provider, p.method)
    _send(ctx, p, lambda: provider.collect(at, Charge(
        id=p.id.hex, amount=p.amount, currency=p.currency, method=p.method, account=p.account, network=p.network,
        description=p.description, payer=payer, return_url=return_url, person=p.person)))
    return p


def pay_out(ctx: Context, amount: Any, account: str, *, method: str = MOBILE_MONEY, currency: str = "",
            network: str = "", name: str = "", purpose: str = "", reference: str = "", description: str = "",
            person: UUID | None = None, test: bool = False) -> Payment:
    """Send money to someone. A ``test`` payout moves no money and needs no balance."""
    p = _record(ctx, PAYOUT, amount, currency, method, account, network, name=name, purpose=purpose,
                reference=reference, description=description, person=person, test=test)
    if not p.test:
        _gate(ctx, PAYOUT)
    p.provider, provider = routing.carrier(ctx, PAYOUT, p.method, p.currency, p.network, purpose=p.purpose,
                                           test=p.test)
    if not p.test:
        _backed(ctx, provider)
    p.fee = (Decimal("0.00") if p.test else
             fees.owed(fees.PAYOUT_FEE, p.provider, p.method, p.currency, p.container_id, p.amount))
    if p.fee:
        if p.fee >= p.amount:
            raise Invalid(fields={"amount": "fee_exceeds_amount"})
        p.amount -= p.fee
    if not p.test:
        ledger.setting_aside(ctx, p)
    store().payments.add(p)
    at = routing.setup_context(ctx, provider, p.method)
    _send(ctx, p, lambda: provider.pay_out(at, _payout(p)))
    return p


def _payout(p: Payment) -> Payout:
    return Payout(id=p.id.hex, amount=p.amount, currency=p.currency, method=p.method, account=p.account,
                  network=p.network, name=p.account_name, description=p.description)


def refundable(ctx: Context, charge: Payment) -> Decimal:
    return rules.refundable(charge, store().payments.refunding(charge.id))


def refund(ctx: Context, charge_id: UUID, amount: Any = None, description: str = "") -> Payment:
    """Give back part (``amount``) or all of what is left of a charge that succeeded."""
    s = store()
    charge = s.payments.locked(charge_id)
    if charge is None or charge.container_id != ctx.container.id:
        raise NotFound(code="payment_not_found")
    refunding = s.payments.refunding(charge.id)
    with refusals():
        wanted = rules.refundable(charge, refunding) if amount in (None, "") else rules.clean_amount(amount)
        rules.check_refund(charge, wanted, refunding)
    p = _record(ctx, REFUND, wanted, charge.currency, charge.method, charge.account, charge.network,
                purpose=charge.purpose, reference=charge.reference, description=description or charge.description,
                person=charge.person, refund_of=charge.id, test=charge.test)
    original = providers().get(charge.provider)
    if original is not None and original.refunds and (charge.test or routing.is_ready(ctx, original)):
        p.provider = charge.provider
        if not p.test:
            ledger.setting_aside(ctx, p)
        s.payments.add(p)
        at = routing.setup_context(ctx, original)
        _send(ctx, p, lambda: original.refund(at, Refund(
            id=p.id.hex, charge_id=charge.id.hex, charge_ref=charge.provider_ref, amount=p.amount,
            currency=p.currency, account=p.account, network=p.network, description=p.description)))
        return p
    p.provider, provider = routing.carrier(ctx, REFUND, p.method, p.currency, p.network, prefer=charge.provider,
                                           purpose=p.purpose, test=p.test)
    if not p.test:
        ledger.setting_aside(ctx, p)
    s.payments.add(p)
    at = routing.setup_context(ctx, provider, p.method)
    _send(ctx, p, lambda: provider.pay_out(at, _payout(p)))
    return p


def _send(ctx: Context, p: Payment, call: Callable[[], Started]) -> None:
    """Hand a recorded payment to its provider, and keep what it answered."""
    try:
        started = call()
    except NotSetUp:
        return _finish(ctx, p, FAILED, "not_set_up")
    except Declined as exc:
        return _finish(ctx, p, FAILED, str(exc) or "declined")
    except Exception:
        log.warning("the payment provider %s failed to take a payment", p.provider, exc_info=True)
        return _finish(ctx, p, FAILED, "provider_error")
    p.provider_ref, p.sent_at = (started.provider_ref or "")[:100], now()
    if started.next_url.startswith("https://") and len(started.next_url) <= 500:
        p.next_url = started.next_url
    if started.status in (SUCCEEDED, FAILED):
        return _finish(ctx, p, started.status, started.detail)
    p.status, p.check_until = SENT, p.sent_at + WAIT[p.kind]
    store().payments.save(p)
    _check_later(p, p.sent_at + FIRST_CHECK)


def _check_later(p: Payment, at) -> None:
    jobs.schedule(CHECK, {"id": str(p.id)}, container=p.container_id, at=at, key=f"payments:check:{p.id}",
                  max_attempts=3)


def settle(ctx: Context, payment_id: UUID, outcome: Outcome) -> Payment | None:
    """A provider's answer for a payment. Answers come at least once: a payment already settled stays so."""
    p = store().payments.locked(payment_id)
    if p is None:
        return None
    to = SUCCEEDED if outcome.succeeded else FAILED
    if rules.can_move(p.status, to):
        if outcome.provider_ref and not p.provider_ref:
            p.provider_ref = outcome.provider_ref[:100]
        _finish(ctx, p, to, outcome.detail)
    return p


def _finish(ctx: Context, p: Payment, to: str, detail: str = "") -> None:
    s = store()
    p.status, p.settled_at = to, now()
    p.detail = " ".join((detail or "").split())[:200] if to == FAILED else ""
    s.payments.save(p)
    if p.test:
        pass  # no money moved: nothing to keep in the ledger
    elif to == SUCCEEDED and p.kind == CHARGE:
        ledger.took(ctx, p)
    elif to == FAILED and p.kind in (PAYOUT, REFUND):
        ledger.gave_back(ctx, p)
    if p.kind == REFUND and to == SUCCEEDED and p.refund_of:
        charge = s.payments.locked(p.refund_of)
        if charge is not None:
            charge.refunded += p.amount
            s.payments.save(charge)
    if to == SUCCEEDED:
        ctx.emit(PaymentSucceeded(payment=p.id, container=p.container_id, kind=p.kind, amount=str(p.amount),
                                  currency=p.currency, method=p.method, provider=p.provider, purpose=p.purpose,
                                  reference=p.reference, refund_of=p.refund_of, test=p.test))
    else:
        ctx.emit(PaymentFailed(payment=p.id, container=p.container_id, kind=p.kind, amount=str(p.amount),
                               currency=p.currency, purpose=p.purpose, reference=p.reference,
                               refund_of=p.refund_of, test=p.test))


def note_ref(ctx: Context, payment_id: UUID, provider_ref: str) -> None:
    """Keep the provider's id for a payment that had none, such as one a provider gives only once the payer
    paid on its page, so that a check can ask by it."""
    p = store().payments.locked(payment_id)
    if p is not None and provider_ref and not p.provider_ref:
        p.provider_ref = provider_ref[:100]
        store().payments.save(p)


def check(ctx: Context, payment_id: UUID, *, again: bool = True) -> Payment | None:
    """Ask a payment's provider what became of it. Without an answer, ask again later, less and less often,
    until the wait is over: then the payment expires."""
    s = store()
    p = s.payments.get(payment_id)
    if p is None or p.status not in (SENT, EXPIRED):
        return p
    provider, outcome = providers().get(p.provider), None
    if provider is not None:
        try:
            at = routing.setup_context(ctx, provider, p.method)
            outcome = provider.check(at, Check(id=p.id.hex, kind=p.kind, provider_ref=p.provider_ref,
                                               method=p.method, network=p.network, amount=p.amount,
                                               currency=p.currency))
        except Exception:
            log.warning("the payment provider %s could not check a payment", p.provider, exc_info=True)
    if outcome is not None:
        return settle(ctx, p.id, outcome)
    at = now()
    if p.status == SENT and p.check_until and at >= p.check_until:
        p = s.payments.locked(p.id)
        if p is not None and rules.can_move(p.status, EXPIRED):
            p.status = EXPIRED
            s.payments.save(p)
        return p
    if again and p.status == SENT:
        waited = at - (p.sent_at or at)
        _check_later(p, at + min(max(waited, FIRST_CHECK), MOST_BETWEEN))
    return p


def get(ctx: Context, payment_id: UUID) -> Payment:
    p = store().payments.get(payment_id)
    if p is None or p.container_id != ctx.container.id:
        raise NotFound(code="payment_not_found")
    return p


def page(ctx: Context, before: str | None, limit: int, **only: Any) -> list[Payment]:
    return store().payments.page(ctx.container.id, before, limit, **only)


def is_open(p: Payment) -> bool:
    return p.status in OPEN
