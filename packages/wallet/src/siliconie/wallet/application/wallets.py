"""Wallets: topping one up by mobile money, paying from it, getting money back into it, sending it to another person
and withdrawing it to a phone.

The money is in payments' ledger, in the wallet's own escrow, held by the platform's root place: a top-up is a charge
in the root place whose money payments sets aside into that escrow; a payment from the wallet is a charge of the
place paid, by the ``wallet`` method, which payments takes from the escrow into the place's balance; a refund goes
back into it. So the platform must hold the money of the root place, and of every place a wallet pays. Money sent to another person moves from one wallet's escrow to the other's;
a withdrawal lets the money go from the escrow into the root place's balance, and pays it out from there to the
person's phone. If that payout fails, payments gives the money back to the balance, and it goes back into the
escrow."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.identity.interface import api as identity
from siliconie.kernel import Context, NotEntitled, new_id, on
from siliconie.kernel.isolation import system_context
from siliconie.payments.interface import api as payments

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused
from .events import Moved, TopUpSettled, WithdrawalSettled
from .ports import as_uuid, entitled, now, store

PURPOSE = "wallet.top_up"
WITHDRAW = "wallet.withdrawal"
MOST = "wallet.most_balance"
MOST_SEND = "wallet.most_send"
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


def top_up(ctx: Context, currency: Any, value: Any, phone: str, network: str, method: str, operation: str, *,
           payer: dict[str, str] | None = None, return_url: str = "") -> tuple[e.TopUp, str]:
    """Ask the person's phone for money to put in their wallet, or for a card send them to the provider's card page
    (the second value; empty for mobile money). It is in the wallet once it came."""
    from siliconie.container.interface import api as containers

    code, amount = rules.currency(currency), rules.amount(value)
    found = containers.root()
    root = found.id if found is not None else ctx.container.root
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
        card = method == "card"
        paid = payments.collect(there, amount, phone, purpose=PURPOSE, reference=str(t.id),
                                network="" if card else network, method=method or "mobile_money", currency=code,
                                description="Wallet top-up", person=ctx.actor.id,
                                payer=(payer or None) if card else None, return_url=return_url if card else "")
        t.payment_id = UUID(str(paid["id"]))
        store().topups.save(t)
    return t, str(paid.get("next_url") or "")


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
           place: UUID | None, description: str, other: UUID | None = None, note: str = "") -> e.Movement:
    m = e.Movement(id=new_id(), wallet_id=w.id, kind=kind, amount=amount, balance=after, payment_id=payment,
                   place_id=place, description=description[:200], created_at=now(), other_person_id=other)
    store().movements.add(m)
    ctx.emit(Moved(wallet=w.id, person=w.person_id, kind=kind, amount=str(amount), balance=str(after),
                   currency=w.currency, place=place, other_person=other, note=note))
    return m


def _open_at_root(ctx: Context, operation: str) -> Any:
    """Work in the platform's root place, where wallets keep their money: refused until the platform holds it."""
    root = ctx.container.root
    if not payments.in_custody(root):
        raise Refused("wallet_not_ready")
    return system_context(root)


# -- sending money to another person ---------------------------------------------------------------------------------
def recipient(ctx: Context, to: str) -> UUID:
    """The person ``to`` names (their phone number, email address or @handle), who can be sent money."""
    found = identity.person_with(to)
    summary = identity.actor(found) if found is not None else None
    if summary is None or not summary.active:
        raise Refused("no_such_recipient")
    if found == ctx.actor.id:
        raise Refused("not_to_yourself")
    return found


def send(ctx: Context, to: str, currency: Any, value: Any, note: Any, operation: str) -> dict[str, Any]:
    """Send money from the person's wallet to another person's, at once. Answers the movement in the sender's
    wallet, and who got it."""
    code, amount, text = rules.currency(currency), rules.amount(value), rules.note(note)
    other = recipient(ctx, to)
    with _open_at_root(ctx, operation) as there:
        if not entitled(there, operation):
            raise NotEntitled()
        mine_found = store().wallets.of(ctx.actor.id, code)
        made = e.Wallet(id=new_id(), person_id=other, currency=code, created_at=now(), updated_at=now())
        theirs_found = store().wallets.ensure(other, code, made)
        # Lock both wallets, always in the same order, so two people sending to each other cannot wait forever.
        ids = sorted({x.id for x in (mine_found, theirs_found) if x is not None}, key=str)
        locked = {i: store().wallets.locked(i) for i in ids}
        w = locked.get(mine_found.id) if mine_found is not None else None
        theirs = locked[theirs_found.id]
        have = balance(w) if w is not None else e.ZERO
        rules.may_send(w, have, amount, Decimal(str(there.settings(MOST_SEND) or 0)))
        theirs_have = balance(theirs)
        rules.may_receive(theirs, theirs_have, _waiting(there, theirs), amount,
                          Decimal(str(there.settings(MOST) or 0)))
        transfer = new_id()
        payments.move_aside(there, e.escrow(w.id), e.escrow(theirs.id), code, amount, f"wallet.send:{transfer}")
        names = identity.actors([ctx.actor.id, other])
        to_name = names[other].display_name if other in names else ""
        from_name = names[ctx.actor.id].display_name if ctx.actor.id in names else ""
        sent = _moved(there, w, e.SENT, -amount, have - amount, transfer, None, text or f"To {to_name}".strip(),
                      other, text)
        _moved(there, theirs, e.RECEIVED, amount, theirs_have + amount, new_id(), None,
               text or f"From {from_name}".strip(), ctx.actor.id, text)
    return {"movement": sent, "person": other, "name": to_name}


# -- money paid in, such as a commission -------------------------------------------------------------------------------
def credit(ctx: Context, person: UUID, currency: Any, value: Any, tag: str, description: str, *,
           from_fees: bool = False) -> e.Movement:
    """Pay into a person's wallet out of the balance of the place in ``ctx``, or out of the platform's fees. Refused
    until the platform holds wallets' money, for a frozen wallet, and over the wallet's limit. Once per ``tag``."""
    code, amount = rules.currency(currency), rules.amount(value)
    root = ctx.container.root
    if not payments.in_custody(root):
        raise Refused("wallet_not_ready")
    with system_context(root) as there:
        made = e.Wallet(id=new_id(), person_id=person, currency=code, created_at=now(), updated_at=now())
        w = store().wallets.locked(store().wallets.ensure(person, code, made).id)
        have = balance(w)
        rules.may_receive(w, have, _waiting(there, w), amount, Decimal(str(there.settings(MOST) or 0)))
        payments.pay_into(ctx, e.escrow(w.id), code, amount, tag, into=root, from_fees=from_fees)
        return _moved(there, w, e.EARNED, amount, have + amount, new_id(), ctx.container.id, description)


# -- withdrawing to a phone ------------------------------------------------------------------------------------------
def withdraw(ctx: Context, currency: Any, value: Any, phone: str, network: str, operation: str) -> e.Withdrawal:
    """Send money from the person's wallet to a phone they proved is theirs. It leaves the wallet now; if the
    payout fails it comes back."""
    code, amount = rules.currency(currency), rules.amount(value)
    to = rules.own_phone(phone, identity.verified_phones(ctx.actor.id))
    if to is None:
        raise Refused("not_your_phone")
    with _open_at_root(ctx, operation) as there:
        if not entitled(there, operation):
            raise NotEntitled()
        found = store().wallets.of(ctx.actor.id, code)
        w = store().wallets.locked(found.id) if found is not None else None
        have = balance(w) if w is not None else e.ZERO
        rules.may_send(w, have, amount, Decimal(str(there.settings(MOST_SEND) or 0)))
        out = e.Withdrawal(id=new_id(), wallet_id=w.id, amount=amount, phone=to, network=network or "",
                           created_at=now(), updated_at=now())
        store().withdrawals.add(out)
        _moved(there, w, e.WITHDRAWAL, -amount, have - amount, out.id, None, f"To {to}")
        payments.let_go(there, e.escrow(w.id), code, amount, f"wallet.withdraw:{out.id}")
        paid = payments.pay_out(there, amount, to, purpose=WITHDRAW, reference=str(out.id), network=network or "",
                                currency=code, description="Wallet withdrawal", person=ctx.actor.id)
        out = store().withdrawals.locked(out.id)  # a payout refused at once has settled it already
        out.payment_id = UUID(str(paid["id"]))
        if out.status == e.WAITING:
            out.received = Decimal(str(paid["amount"]))
        out.updated_at = now()
        store().withdrawals.save(out)
    return out


def withdrawal_of_mine(ctx: Context, withdrawal_id: Any) -> e.Withdrawal:
    found = store().withdrawals.get(as_uuid(withdrawal_id, "no_such_withdrawal"))
    if found is None:
        raise Refused("no_such_withdrawal")
    of_mine(ctx, found.wallet_id)
    return found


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


# -- what became of a withdrawal -------------------------------------------------------------------------------------
def _withdrawal(event: Any) -> e.Withdrawal | None:
    if event.purpose != WITHDRAW or event.kind != "payout":
        return None
    try:
        return store().withdrawals.get(UUID(event.reference))
    except ValueError:
        return None


@on("payments.payment.succeeded")
def withdrawal_succeeded(ctx: Context, event: Any) -> None:
    found = _withdrawal(event)
    if found is None:
        return
    with system_context(event.container) as there:
        out = store().withdrawals.locked(found.id)
        if out.status != e.WAITING:
            return
        out.status, out.received, out.updated_at = e.DONE, Decimal(event.amount), now()
        store().withdrawals.save(out)
        w = store().wallets.get(out.wallet_id)
        there.emit(WithdrawalSettled(withdrawal=out.id, wallet=w.id, person=w.person_id, amount=str(out.amount),
                                     received=str(out.received), currency=w.currency, status=out.status))


@on("payments.payment.failed")
def withdrawal_failed(ctx: Context, event: Any) -> None:
    """Payments gave the money back to the root place's balance: put it back in the wallet."""
    found = _withdrawal(event)
    if found is None:
        return
    with system_context(event.container) as there:
        w = store().wallets.locked(found.wallet_id)
        out = store().withdrawals.locked(found.id)
        if out.status != e.WAITING:
            return
        payments.put_aside(there, e.escrow(w.id), w.currency, out.amount, f"wallet.withdraw:{out.id}")
        detail = (payments.payment(there, event.payment) or {}).get("detail") or ""
        out.status, out.failure, out.received, out.updated_at = e.FAILED, str(detail)[:300], e.ZERO, now()
        store().withdrawals.save(out)
        _moved(there, w, e.RETURNED, out.amount, balance(w), event.payment, None, "Withdrawal did not go through")
        there.emit(WithdrawalSettled(withdrawal=out.id, wallet=w.id, person=w.person_id, amount=str(out.amount),
                                     received="0.00", currency=w.currency, status=out.status))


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


LISTENERS = [payment_succeeded, payment_failed, withdrawal_succeeded, withdrawal_failed, account_closed]
