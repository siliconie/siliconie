"""The ledger's use cases: open accounts, post, reverse; follow a place's payments while the platform holds its
money; record float the platform moves at providers; and check that the books add up.

Custody. The platform holds a place's money once platform staff put the place in custody: from then on, a charge
that succeeds credits the place's balance (and debits the provider's account: float went up), and a payout or a
refund draws on the balance before it goes to the provider. A payout that fails gives the money back to the
balance; one whose answer never came keeps it set aside until the answer comes. A charge for a place whose
balance is frozen lands in suspense, for staff to release.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, Invalid, NotFound, new_id

from ..domain import ledger as g
from ..domain import rules
from ..domain.entities import Payment
from ..domain.errors import Rejected
from .ports import now, providers, refusals, store

PAGE_MOST = 200


# -- accounts ------------------------------------------------------------------

def _open(key: str, kind: str, currency: str, container: UUID, provider: str = "") -> g.Account:
    found = store().ledger.account(key)
    if found is not None:
        return found
    return store().ledger.open(g.Account(id=new_id(), key=key, kind=kind, currency=currency, container_id=container,
                                         provider=provider, created_at=now()))


def held(place: UUID, currency: str) -> g.Account:
    return _open(g.held_key(place, currency), g.HELD, currency, place)


def at_provider(ctx: Context, provider: str, currency: str) -> g.Account:
    return _open(g.provider_key(provider, currency), g.PROVIDER, currency, ctx.container.root, provider)


def platform(ctx: Context, kind: str, currency: str) -> g.Account:
    return _open(g.platform_key(kind, currency), kind, currency, ctx.container.root)


def account(account_id: UUID) -> g.Account:
    found = store().ledger.account_by_id(account_id)
    if found is None:
        raise NotFound(code="ledger_account_not_found")
    return found


# -- posting -------------------------------------------------------------------

def post(ctx: Context, key: str, kind: str, currency: str, lines: list[tuple[g.Account, Decimal]], *,
         place: UUID | None = None, payment: UUID | None = None, reverses: UUID | None = None,
         reference: str = "", memo: str = "") -> g.Posting:
    """Write a posting once. Written again under its key, it answers the first; a different posting under a key
    already used is refused."""
    ledger = store().ledger
    with refusals():
        g.check_lines(lines, currency)
    found = ledger.posting(key)
    if found is not None:
        if not g.same(found, kind, lines):
            raise Conflict(code="posting_key_used")
        return found
    locked = ledger.locked([a.id for a, _ in lines])
    balances: dict[UUID, Decimal] = {}
    written: list[g.Line] = []
    with refusals():
        for a, amount in lines:
            current = locked[a.id]
            current.balance = balances.get(a.id, current.balance)
            balances[a.id] = g.check_movement(current, amount)
            written.append(g.Line(a.id, amount, balances[a.id]))
    posting = g.Posting(id=new_id(), key=key, kind=kind, currency=currency, lines=written, container_id=place,
                        payment_id=payment, reverses=reverses, reference=reference[:100], memo=memo[:200],
                        created_by=ctx.actor.id if (ctx.actor.is_a("person") or ctx.actor.is_a("service")) else None,
                        created_at=now())
    ledger.write(posting, balances)
    return posting


def reverse(ctx: Context, posting_id: UUID, memo: str = "") -> g.Posting:
    """Undo a posting staff made, by posting its opposite. Payments' own postings follow their payments."""
    ledger = store().ledger
    original = ledger.posting_by_id(posting_id)
    if original is None:
        raise NotFound(code="posting_not_found")
    if original.kind not in g.REVERSIBLE:
        raise Conflict(code="posting_not_reversible")
    if original.reversed_by is not None:
        raise Conflict(code="posting_reversed")
    lines = [(account(a), amount) for a, amount in g.reversed_lines(original)]
    done = post(ctx, f"reversal:{original.id}", g.REVERSAL, original.currency, lines, place=original.container_id,
                reverses=original.id, memo=memo or f"Reverses {original.kind}")
    ledger.mark_reversed(original.id, done.id)
    return done


def _amount(value: Any) -> Decimal:
    with refusals():
        return rules.clean_amount(value)


def _currency(value: str) -> str:
    with refusals():
        return rules.clean_currency(value)


def _reference(value: str) -> str:
    text = " ".join((value or "").split())
    if not text or len(text) > 100:
        raise Rejected("reference", "invalid_ledger_reference")
    return text


# -- custody: a place's payments ---------------------------------------------

def in_custody(place: UUID) -> bool:
    return store().ledger.in_custody(place)


def set_custody(ctx: Context, place: UUID, held_: bool) -> None:
    store().ledger.set_custody(place, held_, ctx.actor.id if ctx.actor.is_a("person") else None)


def took(ctx: Context, p: Payment) -> g.Posting | None:
    """A charge succeeded: the provider holds more for us, and the place has more with us."""
    escrow = _escrow_of(p)
    if not in_custody(p.container_id):
        if escrow is not None:  # its money would leave the escrow and land nowhere
            raise Conflict(code="escrow_needs_custody")
        return None
    to, kind, memo = held(p.container_id, p.currency), g.PAYMENT, p.description
    if not g.accepts_credit(to):
        to, kind = platform(ctx, g.SUSPENSE, p.currency), g.HOLD
        memo = "Held: the place's balance takes nothing in"
    source = escrow if escrow is not None else at_provider(ctx, p.provider, p.currency)
    lines = [(source, -p.amount), (to, p.amount - p.fee)]
    if p.fee:
        lines.append((platform(ctx, g.FEES, p.currency), p.fee))
    return post(ctx, f"payment:{p.id}:in", kind, p.currency, lines, place=p.container_id, payment=p.id, memo=memo)


def setting_aside(ctx: Context, p: Payment) -> g.Posting | None:
    """A payout or refund is about to go: take it and its fee from the place's balance, onto the provider's account
    and the fees. Refused when the balance or the provider's float is short, before anything is sent. If it fails,
    ``gave_back`` returns both."""
    escrow = _escrow_of(p)
    if not in_custody(p.container_id):
        if escrow is not None:
            raise Conflict(code="escrow_needs_custody")
        return None
    lines = [(held(p.container_id, p.currency), -(p.amount + p.fee)),
             (escrow if escrow is not None else at_provider(ctx, p.provider, p.currency), p.amount)]
    if p.fee:
        lines.append((platform(ctx, g.FEES, p.currency), p.fee))
    return post(ctx, f"payment:{p.id}:out", g.PAYOUT, p.currency, lines, place=p.container_id, payment=p.id,
                memo=p.description)


def gave_back(ctx: Context, p: Payment) -> g.Posting | None:
    """A payout or refund failed: what was set aside, its fee too, returns to the place's balance."""
    out = store().ledger.posting(f"payment:{p.id}:out")
    if out is None:
        return None
    lines = [(account(a), amount) for a, amount in g.reversed_lines(out)]
    return post(ctx, f"payment:{p.id}:return", g.RETURN, p.currency, lines, place=p.container_id, payment=p.id,
                reverses=out.id, memo="The payout failed")


# -- escrow: a place's money another package sets aside ---------------------

def _escrow_of(p: Payment) -> g.Account | None:
    """For a provider whose money is in escrows: the escrow a charge takes from, or a refund gives back to."""
    provider = providers().get(p.provider)
    if provider is None or not getattr(provider, "escrow", False):
        return None
    charge = store().payments.get(p.refund_of) if p.refund_of else p
    name = (charge.provider_ref if charge is not None else "") or ""
    if not name:
        raise Conflict(code="escrow_unknown")
    found = store().ledger.account(g.escrow_key(name, p.currency))
    if found is None or found.kind != g.ESCROW:
        raise Conflict(code="escrow_unknown")
    return found


def escrow_balance(name: str, currency: str) -> Decimal:
    found = store().ledger.account(g.escrow_key(name, currency))
    return g.ZERO if found is None else found.balance



def _escrow(place: UUID, name: str, currency: str) -> g.Account:
    return _open(g.escrow_key(name, currency), g.ESCROW, currency, place)


def set_aside(ctx: Context, p: Payment, name: str) -> Decimal:
    """Set a charge's money aside in the escrow ``name``: what it credited the place, less any fee. Nothing when
    the platform does not hold the place's money, or the charge went to suspense. Answers what was set aside."""
    credited = store().ledger.posting(f"payment:{p.id}:in")
    if credited is None or credited.kind != g.PAYMENT:
        return g.ZERO
    net = p.amount - p.fee
    lines = [(held(p.container_id, p.currency), -net), (_escrow(p.container_id, name, p.currency), net)]
    post(ctx, f"escrow:{p.id}", g.SET_ASIDE, p.currency, lines, place=p.container_id, payment=p.id,
         memo=f"Set aside: {name}"[:200])
    return net


def let_go(ctx: Context, name: str, currency: str, amount: Decimal, tag: str) -> None:
    """Give ``amount`` of the escrow ``name`` back to the place's balance, once per ``tag``."""
    if amount <= g.ZERO:
        return
    place = ctx.container.id
    lines = [(_escrow(place, name, currency), -amount), (held(place, currency), amount)]
    post(ctx, f"let_go:{name}:{tag}", g.LET_GO, currency, lines, place=place, memo=f"Let go: {name}"[:200])


def put_aside(ctx: Context, name: str, currency: str, amount: Decimal, tag: str) -> None:
    """Take ``amount`` of the place's balance into the escrow ``name``, once per ``tag``: the opposite of
    ``let_go``, such as money a payout gave back."""
    if amount <= g.ZERO:
        return
    place = ctx.container.id
    lines = [(held(place, currency), -amount), (_escrow(place, name, currency), amount)]
    post(ctx, f"put_aside:{name}:{tag}", g.SET_ASIDE, currency, lines, place=place, memo=f"Put aside: {name}"[:200])


def move_aside(ctx: Context, source: str, target: str, currency: str, amount: Decimal, tag: str) -> None:
    """Move ``amount`` from one of the place's escrows to another, once per ``tag``."""
    if amount <= g.ZERO:
        return
    place = ctx.container.id
    lines = [(_escrow(place, source, currency), -amount), (_escrow(place, target, currency), amount)]
    post(ctx, f"move_aside:{tag}", g.SET_ASIDE, currency, lines, place=place, memo=f"{source} to {target}"[:200])


def pay_into(ctx: Context, name: str, currency: str, amount: Decimal, tag: str, *, into: UUID,
             from_fees: bool = False) -> None:
    """Pay ``amount`` into the escrow ``name`` the place ``into`` keeps (such as the platform's root, where wallets keep
    their money): out of the place's balance, or out of the platform's fees. Once per ``tag``; refused when the
    source has too little."""
    if amount <= g.ZERO:
        return
    source = platform(ctx, g.FEES, currency) if from_fees else held(ctx.container.id, currency)
    target = _open(g.escrow_key(name, currency), g.ESCROW, currency, into)
    post(ctx, f"pay_into:{name}:{tag}", g.SET_ASIDE, currency, [(source, -amount), (target, amount)],
         place=None if from_fees else ctx.container.id, memo=f"Paid into {name}"[:200])


# -- the platform's float, suspense and transfers ---------------------------

def fund(ctx: Context, provider: str, currency: str, amount: Any, reference: str, memo: str = "") -> g.Posting:
    """Money the platform put into its account at a provider, such as a bank deposit, so payouts can go."""
    if provider not in providers():
        raise NotFound(code="payment_provider_not_found")
    with refusals():
        currency, total, reference = _currency(currency), _amount(amount), _reference(reference)
    return post(ctx, f"fund:{reference}", g.FUND, currency,
                [(at_provider(ctx, provider, currency), -total), (platform(ctx, g.TREASURY, currency), total)],
                reference=reference, memo=memo)


def opening(ctx: Context, place: UUID, provider: str, currency: str, amount: Any, reference: str,
            memo: str = "") -> g.Posting:
    """A balance the place brought from another system, whose money is already at ``provider`` for the platform:
    the provider holds that much more for us, and the place has that much with us. Once per ``reference``; the
    place must be in custody."""
    if provider not in providers():
        raise NotFound(code="payment_provider_not_found")
    if not in_custody(place):
        raise Conflict(code="opening_needs_custody")
    with refusals():
        currency, total, reference = _currency(currency), _amount(amount), _reference(reference)
    return post(ctx, f"opening:{reference}", g.OPENING, currency,
                [(at_provider(ctx, provider, currency), -total), (held(place, currency), total)], place=place,
                reference=reference, memo=memo or "Opening balance")


def adjust(ctx: Context, place: UUID, currency: str, amount: Any, reason: str, reference: str) -> g.Posting:
    """Staff put ``amount`` on a place's balance (above zero) or took it off (below zero), against the platform's
    treasury, for ``reason``: a correction, a goodwill credit, a charge. Once per ``reference``; the place must be
    in custody, and its balance never goes below zero."""
    if not in_custody(place):
        raise Conflict(code="adjust_needs_custody")
    reason = (reason or "").strip()
    if len(reason) < 3:
        raise Invalid(fields={"reason": "required"})
    with refusals():
        currency, reference = _currency(currency), _reference(reference)
        signed = Decimal(str(amount or "0").replace(",", "").strip())
    if signed == 0 or signed.as_tuple().exponent < -2:
        raise Invalid(fields={"amount": "invalid"})
    return post(ctx, f"adjust:{reference}", g.ADJUST, currency,
                [(held(place, currency), signed), (platform(ctx, g.TREASURY, currency), -signed)], place=place,
                reference=reference, memo=reason)


def restate(ctx: Context, place: UUID, provider: str, currency: str, amount: Any, reference: str, replaces: str,
            memo: str = "") -> g.Posting | None:
    """Bring a place's balance from another system again: reverse the opening posted under ``replaces``, then post
    ``amount`` (when above zero) under ``reference``. For a move done again after it was undone; refused if the
    place has spent what was brought before."""
    with refusals():
        replaces = _reference(replaces)
    before = store().ledger.posting(f"opening:{replaces}")
    if before is not None and before.container_id == place and before.reversed_by is None:
        reverse(ctx, before.id, memo="Balance brought again")
    if Decimal(str(amount or 0)) <= 0:
        return None
    return opening(ctx, place, provider, currency, amount, reference, memo)


def paid_by_hand(ctx: Context, name: str, currency: str, amount: Any, fee: Any, provider: str, tag: str,
                 memo: str = "") -> g.Posting:
    """Money set aside in the place's escrow ``name`` was paid out by staff outside the platform, through
    ``provider``: the provider holds ``amount - fee`` less for us, and ``fee`` is the platform's. Once per ``tag``."""
    if provider not in providers():
        raise NotFound(code="payment_provider_not_found")
    with refusals():
        currency, total, tag = _currency(currency), _amount(amount), _reference(tag)
        cut = Decimal(str(fee or 0))
        if cut < g.ZERO or cut > total:
            raise Rejected("fee", "invalid")
    place = ctx.container.id
    lines = [(_escrow(place, name, currency), -total), (at_provider(ctx, provider, currency), total - cut)]
    if cut:
        lines.append((platform(ctx, g.FEES, currency), cut))
    return post(ctx, f"by_hand:{name}:{tag}", g.BY_HAND, currency, lines, place=place, reference=tag,
                memo=memo or f"Paid out by hand: {name}"[:200])


def withdraw(ctx: Context, provider: str, currency: str, amount: Any, reference: str, memo: str = "") -> g.Posting:
    """Money the platform took out of its account at a provider, such as a settlement to its bank."""
    with refusals():
        currency, total, reference = _currency(currency), _amount(amount), _reference(reference)
    return post(ctx, f"withdraw:{reference}", g.WITHDRAW, currency,
                [(at_provider(ctx, provider, currency), total), (platform(ctx, g.TREASURY, currency), -total)],
                reference=reference, memo=memo)


def move(ctx: Context, source: str, target: str, currency: str, amount: Any, reference: str,
         memo: str = "") -> g.Posting:
    """Float the platform moved from one provider to another."""
    if source == target:
        raise Conflict(code="same_provider")
    with refusals():
        currency, total, reference = _currency(currency), _amount(amount), _reference(reference)
    return post(ctx, f"move:{reference}", g.MOVE, currency,
                [(at_provider(ctx, source, currency), total), (at_provider(ctx, target, currency), -total)],
                reference=reference, memo=memo)


def transfer(ctx: Context, source: UUID, target: UUID, amount: Any, reference: str, memo: str = "") -> g.Posting:
    """Money moved between two balances the platform keeps: a place's, the fees' or suspense. Providers' and the
    treasury's accounts move only with float."""
    a, b = account(source), account(target)
    if a.id == b.id or {a.kind, b.kind} & {g.PROVIDER, g.TREASURY}:
        raise Conflict(code="transfer_not_allowed")
    with refusals():
        total, reference = _amount(amount), _reference(reference)
    place = a.container_id if a.kind == g.HELD else b.container_id if b.kind == g.HELD else None
    return post(ctx, f"transfer:{reference}", g.TRANSFER, a.currency, [(a, -total), (b, total)], place=place,
                reference=reference, memo=memo)


def release(ctx: Context, payment_id: UUID, memo: str = "") -> g.Posting:
    """Credit a charge held in suspense to its place's balance, now that it may take it."""
    hold = store().ledger.posting(f"payment:{payment_id}:in")
    if hold is None or hold.kind != g.HOLD or hold.container_id is None:
        raise NotFound(code="nothing_held")
    suspense = platform(ctx, g.SUSPENSE, hold.currency)
    amount = sum((x.amount for x in hold.lines if x.account_id == suspense.id), g.ZERO)
    lines = [(suspense, -amount), (held(hold.container_id, hold.currency), amount)]
    return post(ctx, f"release:{payment_id}", g.RELEASE, hold.currency, lines, place=hold.container_id,
                payment=payment_id, memo=memo or "Released from suspense")


def set_status(ctx: Context, account_id: UUID, status: str) -> g.Account:
    if status not in g.ACCOUNT_STATUSES:
        raise Conflict(code="invalid_account_status")
    a = account(account_id)
    if a.status == g.CLOSED:
        raise Conflict(code="account_already_closed")
    if status == g.CLOSED and a.balance != g.ZERO:
        raise Conflict(code="account_not_empty")
    store().ledger.set_status(a.id, status)
    return account(a.id)


# -- reading -------------------------------------------------------------------

def balances(place: UUID) -> list[g.Account]:
    return store().ledger.accounts(kind=g.HELD, container_id=place)


def statement(account_id: UUID, before: str | None, limit: int):
    return store().ledger.lines_of(account_id, int(before) if before else None, min(limit, PAGE_MOST))


def check() -> dict[str, Any]:
    """Whether the books add up: every posting to zero, and every balance to its lines. It only reports."""
    ledger = store().ledger
    unbalanced, drifted = ledger.unbalanced(50), ledger.drifted(50)
    return {"balanced": not unbalanced and not drifted, "checked_at": now(),
            "unbalanced_postings": [{"posting": p, "sum": str(total)} for p, total in unbalanced],
            "drifted_accounts": [{"account": a, "balance": str(b), "lines": str(total)} for a, b, total in drifted]}
