"""Wallets: topping one up by mobile money, paying from it and getting money back into it.

The money is in payments' ledger, in the wallet's own escrow, held by the platform's root place: a top-up is a charge
in the root place whose money payments sets aside into that escrow; a payment from the wallet is a charge of the
place paid, by the ``wallet`` method, which payments takes from the escrow into the place's balance; a refund goes
back into it. So the platform must hold the money of the root place, and of every place a wallet pays."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, NotEntitled, new_id, on
from siliconie.kernel.isolation import system_context
from siliconie.payments.interface import api as payments

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused
from .events import Moved, TopUpSettled
from .ports import as_uuid, entitled, now, store

PURPOSE = "wallet.top_up"
MOST = "wallet.most_balance"
OVER = ("failed", "expired")


def balance(w: e.Wallet) -> Decimal:
    return Decimal(payments.escrow_balance(e.escrow(w.id), w.currency))


def mine(ctx: Context) -> list[e.Wallet]:
    return store().wallets.of_person(ctx.actor.id)


def of_mine(ctx: Context, wallet_id: Any) -> e.Wallet:
    found = store().wallets.get(as_uuid(wallet_id, "no_such_wallet"))
    if found is None or found.person_id != ctx.actor.id:
        raise Refused("no_such_wallet")
    return found


def _waiting(there: Context, w: e.Wallet) -> Decimal:
    """Top-ups that may still come. One nobody answered for is not counted, though it still counts if it comes."""
    out = e.ZERO
    for t in store().topups.waiting(w.id):
        found = payments.payment(there, t.payment_id) if t.payment_id else None
        if found is not None and found["status"] not in OVER:
            out += t.amount
    return out


def top_up(ctx: Context, currency: Any, value: Any, phone: str, network: str, method: str, operation: str
           ) -> e.TopUp:
    """Ask the person's phone for money to put in their wallet. It is in the wallet once it came."""
    code, amount = rules.currency(currency), rules.amount(value)
    root = ctx.container.root
    if not payments.in_custody(root):
        raise Refused("wallet_not_ready")  # the platform does not hold money yet, so it cannot keep any for people
    with system_context(root) as there:
        if not entitled(there, operation):
            raise NotEntitled()
        made = e.Wallet(id=new_id(), person_id=ctx.actor.id, currency=code, created_at=now(), updated_at=now())
        w = store().wallets.locked(store().wallets.ensure(ctx.actor.id, code, made).id)
        most = Decimal(str(there.settings(MOST) or 0))
        rules.may_top_up(w, balance(w), _waiting(there, w), amount, most)
        t = e.TopUp(id=new_id(), wallet_id=w.id, amount=amount, created_at=now(), updated_at=now())
        store().topups.add(t)
        paid = payments.collect(there, amount, phone, purpose=PURPOSE, reference=str(t.id), network=network,
                                method=method or "mobile_money", currency=code, description="Wallet top-up",
                                person=ctx.actor.id)
        t.payment_id = UUID(str(paid["id"]))
        store().topups.save(t)
    return t


def top_up_of_mine(ctx: Context, top_up_id: Any) -> e.TopUp:
    found = store().topups.get(as_uuid(top_up_id, "no_such_top_up"))
    if found is None:
        raise Refused("no_such_top_up")
    of_mine(ctx, found.wallet_id)
    return found


def statement(wallet_id: UUID, before: str | None, limit: int) -> list[e.Movement]:
    return store().movements.page(wallet_id, before, limit)


def freeze(wallet_id: Any, frozen: bool, reason: str) -> e.Wallet:
    w = store().wallets.locked(as_uuid(wallet_id, "no_such_wallet"))
    if w is None:
        raise Refused("no_such_wallet")
    w.status, w.frozen_reason, w.updated_at = (e.FROZEN if frozen else e.ACTIVE), (reason if frozen else ""), now()
    store().wallets.save(w)
    return w


def _moved(ctx: Context, w: e.Wallet, kind: str, amount: Decimal, after: Decimal, payment: UUID,
           place: UUID | None, description: str) -> e.Movement:
    m = e.Movement(id=new_id(), wallet_id=w.id, kind=kind, amount=amount, balance=after, payment_id=payment,
                   place_id=place, description=description[:200], created_at=now())
    store().movements.add(m)
    ctx.emit(Moved(wallet=w.id, person=w.person_id, kind=kind, amount=str(amount), balance=str(after),
                   currency=w.currency, place=place))
    return m


# -- the wallet as a way of paying (``infrastructure.provider``) --------------------------------------------------
def pay(ctx: Context, payment_id: UUID, person: UUID | None, currency: str, amount: Decimal, description: str) -> str:
    """Take a payment from the person's wallet in the place in ``ctx``. Answers the escrow payments takes it from, or
    raises Refused with why not. The wallet is held until the payment is written, so two payments cannot both
    spend the same money."""
    found = store().wallets.of(person, currency) if person is not None else None
    w = store().wallets.locked(found.id) if found is not None else None
    have = balance(w) if w is not None else e.ZERO
    why = rules.may_pay(w, have, amount)
    if why:
        raise Refused(why)
    _moved(ctx, w, e.PAYMENT, -amount, have - amount, payment_id, ctx.container.id, description)
    return e.escrow(w.id)


def give_back(ctx: Context, refund_id: UUID, charge_id: UUID, amount: Decimal, description: str) -> None:
    """A place gave back some of what a wallet paid it. Payments has put the money back in the escrow already."""
    paid = store().movements.by_payment(charge_id)
    if paid is None:
        raise Refused("no_such_wallet_payment")
    w = store().wallets.locked(paid.wallet_id)
    _moved(ctx, w, e.REFUND, amount, balance(w), refund_id, ctx.container.id, description or "Refund")


# -- what became of a top-up -----------------------------------------------------------------------------------------
def _of(event: Any) -> e.TopUp | None:
    if event.purpose != PURPOSE or event.kind != "charge":
        return None
    try:
        return store().topups.get(UUID(event.reference))
    except ValueError:
        return None


@on("payments.payment.succeeded")
def payment_succeeded(ctx: Context, event: Any) -> None:
    found = _of(event)
    if found is None:
        return
    with system_context(event.container) as there:
        w = store().wallets.locked(found.wallet_id)
        t = store().topups.locked(found.id)
        if t.status in (e.DONE, e.KEPT):
            return  # events come at least once
        net = Decimal(payments.set_aside(there, event.payment, e.escrow(w.id)))
        if net > 0:
            _moved(there, w, e.TOP_UP, net, balance(w), event.payment, None, "Top-up")
            t.status, t.credited, t.failure = e.DONE, net, ""
        else:  # the platform took it in elsewhere: staff put it right
            t.status, t.failure = e.KEPT, "The money came but did not reach the wallet."
        t.updated_at = now()
        store().topups.save(t)
        there.emit(TopUpSettled(top_up=t.id, wallet=w.id, person=w.person_id, amount=str(t.amount),
                                credited=str(t.credited), currency=w.currency, status=t.status))


@on("payments.payment.failed")
def payment_failed(ctx: Context, event: Any) -> None:
    found = _of(event)
    if found is None or found.status != e.WAITING:
        return
    with system_context(event.container) as there:
        t = store().topups.locked(found.id)
        if t.status != e.WAITING:
            return
        detail = (payments.payment(there, event.payment) or {}).get("detail") or ""
        t.status, t.failure, t.updated_at = e.FAILED, str(detail)[:300], now()
        store().topups.save(t)
        w = store().wallets.get(t.wallet_id)
        there.emit(TopUpSettled(top_up=t.id, wallet=w.id, person=w.person_id, amount=str(t.amount),
                                credited="0.00", currency=w.currency, status=t.status))


@on("identity.account.closed")
def account_closed(ctx: Context, event: Any) -> None:
    """The money stays, frozen, for staff to settle with the person."""
    for w in store().wallets.of_person(event.person):
        freeze(w.id, True, "The account was closed.")


LISTENERS = [payment_succeeded, payment_failed, account_closed]
