"""The one place where what a customer owes ever changes.

Each change holds the customer's record first and then writes to the place's books, in one transaction. If the books
refuse, nothing is written here either, so the two cannot disagree. Payments made online are the exception: finance
books those by itself, against what is owed to the place, as ``infrastructure.booking`` asks."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.finance.interface import api as finance
from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from . import customers
from .events import LimitNear, MovementMade
from .ports import as_uuid, now, person_of, store

BOOKS = "credit"  # the source of credit's entries in the books


def _account(ctx: Context, code: str, usual: str) -> UUID:
    """The account in the books on the other side: the one with the code, or the usual one."""
    found = finance.account(ctx, code) if code else finance.kept_account(ctx, usual)
    if found is None or not found["active"] or found["role"] == "receivables":
        raise Rejected("account", "credit_account_unknown")
    return found["id"]


def _book(ctx: Context, movement_id: UUID, delta: Decimal, against: UUID, memo: str) -> UUID:
    owed = finance.kept_account(ctx, "receivables")["id"]
    more, less = (owed, against) if delta > 0 else (against, owed)
    return finance.post(ctx, [{"account": str(more), "debit": str(abs(delta))},
                              {"account": str(less), "credit": str(abs(delta))}], memo=memo[:200], source=BOOKS,
                        reference=str(movement_id))["id"]


def move(ctx: Context, c: e.Customer, kind: str, delta: Decimal, *, note: str = "", against: UUID | None = None,
         **more: Any) -> e.Movement:
    """``c`` is held, and the rules were asked. Without ``against``, somebody else books it."""
    s, at, before, key = store(), now(), c.balance, new_id()
    entry = _book(ctx, key, delta, against, f"{c.name}: {note or kind}") if against is not None else None
    c.balance += delta
    if c.balance != 0:
        c.closed = False  # a debt, or money of theirs, must not go out of sight
    made = e.Movement(id=key, container_id=c.container_id, customer_id=c.id, kind=kind, delta=delta, balance=c.balance,
                      note=note, against=against, entry_id=entry, created_by=person_of(ctx), created_at=at, **more)
    s.movements.add(made)
    if made.undoes is not None:
        s.movements.undone(made.undoes, made.id)
    if kind == e.CHARGE:
        c.charged_at = at
    elif kind == e.PAYMENT:
        c.paid_at = at
    if c.balance <= 0:
        c.owing_since = None
    elif kind == e.UNDO or delta < 0:
        c.owing_since = s.movements.owing_since(c.id, c.balance)
    elif before <= 0:
        c.owing_since = at
    c.updated_at = at
    s.customers.save(c)
    currency = finance.currency(ctx)
    ctx.emit(MovementMade(movement=made.id, container=c.container_id, customer=c.id, kind=kind, delta=str(delta),
                          balance=str(c.balance), currency=currency, source=made.source, reference=made.reference,
                          by=made.created_by))
    used = rules.used(c.balance, c.limit)
    if delta > 0 and used > rules.used(before, c.limit):
        ctx.emit(LimitNear(customer=c.id, container=c.container_id, balance=str(c.balance), limit=str(c.limit),
                           currency=currency, reached=used == e.FULL, by=made.created_by))
    return made


def charge(ctx: Context, customer_id: Any, value: Any, note: Any, *, source: str = "", reference: str = "",
           account: str = "") -> e.Movement:
    """They took something on credit. For a package's own sale, ``source`` and ``reference`` name it: asking again for
    the same sale answers the first charge."""
    amount, said = rules.amount(value), rules.text(note, "note", 300)
    c = customers.get(ctx, customer_id, lock=True)
    if source:
        reference = rules.text(reference, "reference", 64, required=True)
        found = store().movements.by_source(c.container_id, source, reference)
        if found is not None:
            if (found.customer_id, found.delta) != (c.id, amount):
                raise Refused("credit_already_charged")
            if found.undone_by is not None:
                raise Refused("credit_already_undone")  # the sale was called off: a new one needs a new reference
            return found
    rules.may_owe_more(c, amount)
    return move(ctx, c, e.CHARGE, amount, note=said, against=_account(ctx, account, "sales"), source=source,
                reference=reference)


def record(ctx: Context, customer_id: Any, value: Any, method: str, note: Any, *, keep_extra: bool = False
           ) -> e.Movement:
    """They paid at the place: cash, or money that already arrived."""
    amount, said = rules.amount(value), rules.text(note, "note", 300)
    if method not in e.METHODS:
        raise Rejected("method", "credit_bad_method")
    c = customers.get(ctx, customer_id, lock=True)
    rules.may_owe_less(c, amount, keep_extra=keep_extra)
    return move(ctx, c, e.PAYMENT, -amount, note=said, against=_account(ctx, "", method), method=method)


def adjust(ctx: Context, customer_id: Any, value: Any, reason: Any, *, account: str = "", keep_extra: bool = False
           ) -> e.Movement:
    """Put a balance right: above zero they owe more, below zero less, such as a debt given up on."""
    delta, said = rules.amount(value, signed=True), rules.text(reason, "reason", 300, required=True)
    c = customers.get(ctx, customer_id, lock=True)
    if delta > 0:
        rules.may_owe_more(c, delta)
    else:
        rules.may_owe_less(c, -delta, keep_extra=keep_extra)
    return move(ctx, c, e.ADJUSTMENT, delta, note=said,
                against=_account(ctx, account, "other_income" if delta > 0 else "expenses"))


def _undo(ctx: Context, movement_id: UUID, customer_id: UUID, reason: Any) -> e.Movement:
    said = rules.text(reason, "reason", 300, required=True)
    c = customers.get(ctx, customer_id, lock=True)
    found = store().movements.get(movement_id)  # read once nobody else can change it
    if found.undone_by is not None or found.undoes is not None:
        raise Refused("credit_already_undone")
    return move(ctx, c, e.UNDO, -found.delta, note=said, against=found.against, undoes=found.id)


def undo(ctx: Context, movement_id: Any, reason: Any) -> e.Movement:
    """Take back something recorded by mistake, in the books too. Both stay in the history."""
    found = store().movements.get(as_uuid(movement_id, "no_such_movement"))
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_movement")
    if found.payment_id is not None:
        raise Refused("credit_paid_online")
    if found.source:
        raise Refused("credit_undone_elsewhere")
    return _undo(ctx, found.id, found.customer_id, reason)


def cancel(ctx: Context, source: str, reference: str, reason: Any) -> e.Movement | None:
    """The package's sale was called off: so is its charge. None when it was never charged. Asking again answers the
    first."""
    found = store().movements.by_source(ctx.container.id, source, reference)
    if found is None:
        return None
    customers.get(ctx, found.customer_id, lock=True)
    found = store().movements.get(found.id)
    if found.undone_by is not None:
        return store().movements.get(found.undone_by)
    return _undo(ctx, found.id, found.customer_id, reason)


def history(ctx: Context, customer_id: Any, before: str | None, limit: int) -> list[e.Movement]:
    return store().movements.page(customers.get(ctx, customer_id).id, before, limit)
