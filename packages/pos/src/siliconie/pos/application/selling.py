"""Ringing up a sale, and voiding it.

Everything a sale does happens in one transaction: its record, the stock it takes, and its money in the books, so
either all of it happened or none. The money goes in three ways:

- **cash:** pos posts Cash / Sales itself;
- **mobile money:** payments asks the buyer's phone, and finance books the payment by itself once it comes (Mobile money
  / Sales); until then the stock is held, and taken once it comes;
- **credit:** credit charges the customer and posts Money owed to us / Sales itself.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.credit.interface import api as credit
from siliconie.finance.interface import api as finance
from siliconie.inventory.interface import api as inventory
from siliconie.kernel import Context, Forbidden, allowed, new_id, on
from siliconie.kernel.isolation import system_context
from siliconie.payments.interface import api as payments

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import SaleDone, SaleFailed, SaleVoided
from .ports import as_uuid, now, person_of, store, zone

PURPOSE = "pos.sale"
BOOKS = "pos"  # the source of pos's entries in the books, and of its charges in credit
CREDIT = "credit.charge"  # selling on credit needs this too


def _stock_ref(s: e.Sale) -> str:
    return f"pos:{s.id}"


def _priced(ctx: Context, lines: Any, currency: str) -> list[dict[str, Any]]:
    """Each line as inventory says it is now: its title, options and price. The till says only what and how many."""
    out = []
    for i, (key, qty) in enumerate(rules.wanted(lines)):
        try:
            found = inventory.variant(UUID(key))
        except ValueError:
            found = None
        if found is None or str(found["place"]) != str(ctx.container.id):
            raise Rejected(f"lines.{i}.variant", "pos_no_such_variant")
        if found["status"] != "active" or not found["active"]:
            raise Refused("pos_not_for_sale")
        if found["bookable"] or found["kind"] == "digital":
            raise Refused("pos_not_at_till")  # a slot to choose, or goods to hand to a named buyer
        if found["currency"] != currency:
            raise Refused("pos_wrong_currency")
        price = Decimal(found["price"])
        out.append({"variant": str(found["id"]), "item": str(found["item"]), "title": found["title"],
                    "options": found["options"], "sku": found["sku"], "quantity": str(qty),
                    "unit_price": str(price), "total": str(rules.line_total(price, qty))})
    return out


def _stock_lines(s: e.Sale) -> list[dict[str, str]]:
    return [{"variant": x["variant"], "quantity": x["quantity"]} for x in s.lines]


def sell(ctx: Context, reference: Any, lines: Any, method: str, *, tendered: Any = None, customer: Any = None,
         phone: str = "", network: str = "", note: Any = "", sold_at: datetime | None = None) -> e.Sale:
    """Ring up a sale. Sending one again with the same ``reference`` answers the first, whatever else it says."""
    ref = rules.reference(reference)
    store().sales.hold(ctx.container.id, ref)  # a sale sent twice at once waits here, then is answered
    found = store().sales.by_reference(ctx.container.id, ref)
    if found is not None:
        return found
    if method not in e.METHODS:
        raise Rejected("method", "pos_bad_method")
    at = now()
    when = rules.sold_at(sold_at, at)
    currency = finance.currency(ctx)
    priced = _priced(ctx, lines, currency)
    total = sum((Decimal(x["total"]) for x in priced), Decimal("0.00"))
    if total <= 0:
        raise Refused("pos_nothing_to_pay")
    s = e.Sale(id=new_id(), container_id=ctx.container.id, number=0, reference=ref, method=method, status=e.DONE,
               lines=priced, total=total, currency=currency, note=" ".join(str(note or "").split())[:300],
               sold_at=when, created_by=person_of(ctx), created_at=at, updated_at=at)
    if method == e.CASH:
        given = None if tendered in (None, "") else rules.money(tendered, "tendered")
        s.tendered, s.change = rules.cash(total, given)
    elif method == e.CREDIT:
        if customer in (None, ""):
            raise Rejected("customer", "required")
        if not allowed(ctx, CREDIT):
            raise Forbidden()
        s.customer_id = as_uuid(customer, "no_such_customer")
    else:  # mobile money or card: the buyer pays now, on their phone or on the card page
        if not str(phone or "").strip():
            raise Rejected("phone", "required")
        if when < at - timedelta(minutes=5):
            raise Rejected("sold_at", "pos_mobile_money_now")  # the buyer confirms on their phone now
        s.status = e.WAITING
    store().sales.add(s)
    if method in e.PAID_LATER:
        inventory.reserve(ctx, _stock_lines(s), _stock_ref(s), minutes=e.HOLD_MINUTES)
        account = str(phone).strip()
        card = method == e.CARD  # ``phone`` is then the buyer's email or phone, for the card page
        payer = ({"email": account} if "@" in account else {"phone": account}) if card else None
        paid = payments.collect(ctx, total, account, purpose=PURPOSE, reference=str(s.id),
                                network="" if card else network, method=method, payer=payer,
                                currency=currency, description=f"Receipt {s.number}")
        s.payment_id = UUID(str(paid["id"]))
        store().sales.save(s)
        return s
    inventory.commit(ctx, _stock_ref(s), _stock_lines(s))
    if method == e.CASH:
        s.entry_id = _book(ctx, s, f"Receipt {s.number}", s.id.hex, reverse=False)
    else:
        credit.charge(ctx, s.customer_id, total, source=BOOKS, reference=str(s.id), note=f"Receipt {s.number}")
    store().sales.save(s)
    _done(ctx, s)
    return s


def _book(ctx: Context, s: e.Sale, memo: str, reference: str, *, reverse: bool) -> UUID:
    cash, sales = finance.kept_account(ctx, "cash")["id"], finance.kept_account(ctx, "sales")["id"]
    more, less = (sales, cash) if reverse else (cash, sales)
    return finance.post(ctx, [{"account": str(more), "debit": str(s.total)},
                              {"account": str(less), "credit": str(s.total)}], memo=memo,
                        on=s.sold_at.astimezone(zone(ctx)).date() if not reverse else None, source=BOOKS,
                        reference=reference)["id"]


def _done(ctx: Context, s: e.Sale) -> None:
    ctx.emit(SaleDone(sale=s.id, container=s.container_id, number=s.number, method=s.method, total=str(s.total),
                      currency=s.currency, cashier=s.created_by))


def get(ctx: Context, sale_id: Any, *, lock: bool = False) -> e.Sale:
    key = as_uuid(sale_id, "no_such_sale")
    found = store().sales.locked(key) if lock else store().sales.get(key)
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_sale")
    return found


def void(ctx: Context, sale_id: Any, reason: Any) -> e.Sale:
    """Call a sale off: the stock comes back, and the money is put right. Cash is taken out of the books; a sale on
    credit is called off in credit; mobile money is sent back. A sale still waiting for its money is called off, and
    the money is sent back if it comes after all."""
    said = " ".join(str(reason or "").split())
    if not said:
        raise Rejected("reason", "required")
    if len(said) > 300:
        raise Rejected("reason", "too_long")
    s = get(ctx, sale_id, lock=True)
    rules.voidable(s)
    if s.status == e.WAITING:
        inventory.release(ctx, _stock_ref(s))
    else:
        inventory.void(ctx, _stock_ref(s))
        if s.method == e.CASH:
            _book(ctx, s, f"Receipt {s.number} voided: {said}"[:200], f"{s.id.hex}:void", reverse=True)
        elif s.method == e.CREDIT:
            credit.cancel(ctx, source=BOOKS, reference=str(s.id), reason=said)
        else:
            s.refund_id = UUID(str(payments.refund(ctx, s.payment_id, None, f"Receipt {s.number} voided")["id"]))
    at = now()
    s.status, s.void_reason, s.voided_by, s.voided_at, s.updated_at = e.VOIDED, said, person_of(ctx), at, at
    store().sales.save(s)
    ctx.emit(SaleVoided(sale=s.id, container=s.container_id, number=s.number, method=s.method, total=str(s.total),
                        currency=s.currency, reason=said, by=s.voided_by))
    return s


def check(ctx: Context, sale_id: Any) -> e.Sale:
    """Ask the provider now what became of a mobile money sale's payment. The answer comes as an event."""
    s = get(ctx, sale_id)
    if s.status == e.WAITING and s.payment_id is not None:
        payments.check(ctx, s.payment_id)
    return s


# -- what became of the money -----------------------------------------------------------------------------------------
def _of(event: Any) -> e.Sale | None:
    if event.purpose != PURPOSE or event.kind != "charge":
        return None
    try:
        return store().sales.get(UUID(event.reference))
    except ValueError:
        return None


@on("payments.payment.succeeded")
def payment_succeeded(ctx: Context, event: Any) -> None:
    found = _of(event)
    if found is None:
        return
    with system_context(found.container_id) as there:
        s = store().sales.locked(found.id)
        if s.status == e.DONE:
            return  # events come at least once
        if s.status == e.VOIDED:
            if s.refund_id is None:  # called off while waiting: the money goes back
                s.refund_id = UUID(str(payments.refund(there, s.payment_id, None,
                                                       f"Receipt {s.number} voided")["id"]))
                store().sales.save(s)
            return
        inventory.commit(there, _stock_ref(s), _stock_lines(s))  # what is held, or the lines if the hold ran out
        s.status, s.failure, s.updated_at = e.DONE, "", now()
        store().sales.save(s)
        _done(there, s)


@on("payments.payment.failed")
def payment_failed(ctx: Context, event: Any) -> None:
    found = _of(event)
    if found is None or found.status != e.WAITING:
        return
    with system_context(found.container_id) as there:
        s = store().sales.locked(found.id)
        if s.status != e.WAITING:
            return
        inventory.release(there, _stock_ref(s))
        detail = (payments.payment(there, s.payment_id) or {}).get("detail") or ""
        s.status, s.failure, s.updated_at = e.FAILED, str(detail)[:300], now()
        store().sales.save(s)
        there.emit(SaleFailed(sale=s.id, container=s.container_id, number=s.number, cashier=s.created_by))


LISTENERS = [payment_succeeded, payment_failed]
