"""A trade from agreed to closed: each stage by whoever it belongs to, billing on confirmation, goods out of the lot
on dispatch, and settled only once delivered and paid."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.billing.interface import api as billing
from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Moved, Recalled
from .ports import as_uuid, goods, now, offers, store, today

ZERO = Decimal("0.00")


def trade(ctx: Context, key: Any, *, lock: bool = False, person: UUID | None = None) -> e.Trade:
    k = as_uuid(key, "trade") or UUID(int=0)
    x = store().trades.locked(k) if lock else store().trades.get(k)
    if x is None or (person is None and x.container_id != ctx.container.id) or \
            (person is not None and x.person_id != person):
        raise Refused("no_such_trade")
    return x


def _step(ctx: Context, x: e.Trade, to: str, note: str = "") -> None:
    if to != e.CANCELLED and to not in e.NEXT[x.stage]:
        raise Refused("trade_not_at_that_stage")
    x.stage = to
    x.timeline.append({"stage": to, "at": now().isoformat(), "by": str(ctx.actor.id) if ctx.actor else "",
                       "note": note})
    store().trades.save(x)
    ctx.emit(Moved(trade=x.id, container=x.container_id, reference=x.reference, title=x.title, person=x.person_id,
                   made_by=x.made_by, stage=to, note=note))
    ctx.changed("trades.trade", resource=x.id)


def create(ctx: Context, given: dict[str, Any]) -> e.Trade:
    person = as_uuid(given.get("person"), "person")
    if person is None:
        raise Rejected("person", "required")
    quantity = rules.number(given.get("quantity"), "quantity", "0.0001")
    if quantity <= 0:
        raise Rejected("quantity", "out_of_range")
    price = rules.number(given.get("unit_price"), "unit_price", "0.01")
    lot = as_uuid(given.get("lot"), "lot")
    unit = rules.text(given.get("unit") or "", "unit", 20)
    if lot is not None:
        source = goods()
        found = source.describe(ctx.container.id, lot) if source else None
        if found is None:
            raise Rejected("lot", "no_such_trade_goods")
        if not found["active"] or Decimal(found["quantity"]) < quantity:
            raise Rejected("quantity", "more_than_the_goods_hold")
        unit = unit or found["unit"]
    incoterm = (given.get("incoterm") or "EXW").upper()
    if incoterm not in e.INCOTERMS:
        raise Rejected("incoterm", "invalid_incoterm")
    pct = int(given.get("deposit_percent") or 0)
    if not 0 <= pct <= 100:
        raise Rejected("deposit_percent", "out_of_range")
    year = now().year
    total = (quantity * price).quantize(rules.CENT)
    x = e.Trade(id=new_id(), container_id=ctx.container.id,
                reference=f"T-{year}-{store().trades.count(ctx.container.id, year) + 1:04d}", person_id=person,
                title=rules.text(given.get("title"), "title", 160, needed=True), quantity=quantity,
                unit=unit or "kg", unit_price=price,
                currency=rules.text(given.get("currency") or ctx.settings("trades.currency") or "USD", "currency", 3,
                                    needed=True).upper(),
                total=total, lot_id=lot, deposit_percent=pct, deposit=rules.share(total, pct), incoterm=incoterm,
                delivery_place=rules.text(given.get("delivery_place"), "delivery_place", 200),
                delivery_by=rules.day(given.get("delivery_by"), "delivery_by"),
                terms=str(given.get("terms") or "")[:5000].strip(), made_by=ctx.actor.id, created_at=now(),
                timeline=[])
    store().trades.add(x)
    x.stage = e.AGREED
    x.timeline.append({"stage": e.AGREED, "at": now().isoformat(), "by": str(ctx.actor.id), "note": ""})
    store().trades.save(x)
    ctx.emit(Moved(trade=x.id, container=x.container_id, reference=x.reference, title=x.title, person=x.person_id,
                   made_by=x.made_by, stage=e.AGREED, note=""))
    ctx.changed("trades.trade", resource=x.id)
    return x


def from_quote(ctx: Context, given: dict[str, Any]) -> e.Trade:
    """Carry an accepted quote on as a trade, already confirmed: the quote's buyer, price and terms, and its invoices,
    so nothing is billed twice. Each quote becomes one trade at most."""
    source = offers()
    key = as_uuid(given.get("quote"), "quote")
    q = source.describe(ctx.container.id, key) if source and key else None
    if q is None:
        raise Rejected("quote", "no_such_trade_quote")
    if q["status"] not in ("accepted", "paid"):
        raise Rejected("quote", "quote_not_accepted")
    if store().trades.by_quote(key) is not None:
        raise Refused("quote_already_a_trade")
    lines = q["lines"]
    if given.get("quantity") not in (None, ""):
        quantity = rules.number(given["quantity"], "quantity", "0.0001")
    elif len(lines) == 1:
        quantity = rules.number(lines[0]["quantity"], "quantity", "0.0001")
    else:
        raise Rejected("quantity", "required")
    if quantity <= 0:
        raise Rejected("quantity", "out_of_range")
    unit = rules.text(given.get("unit") or (lines[0].get("unit") if len(lines) == 1 else ""), "unit", 20)
    total = Decimal(str(q["total"]))
    lot = as_uuid(given.get("lot"), "lot")
    if lot is not None:
        found = goods().describe(ctx.container.id, lot) if goods() else None
        if found is None:
            raise Rejected("lot", "no_such_trade_goods")
        if not found["active"] or Decimal(found["quantity"]) < quantity:
            raise Rejected("quantity", "more_than_the_goods_hold")
        unit = unit or found["unit"]
    incoterm = (given.get("incoterm") or "EXW").upper()
    if incoterm not in e.INCOTERMS:
        raise Rejected("incoterm", "invalid_incoterm")
    year, at = now().year, now().isoformat()
    x = e.Trade(id=new_id(), container_id=ctx.container.id,
                reference=f"T-{year}-{store().trades.count(ctx.container.id, year) + 1:04d}",
                person_id=as_uuid(q["person"], "quote"), title=q["title"], quantity=quantity, unit=unit or "kg",
                unit_price=(total / quantity).quantize(rules.CENT), currency=q["currency"], total=total, lot_id=lot,
                quote_id=key, deposit_percent=int(q["deposit_percent"]), deposit=Decimal(str(q["deposit"])),
                incoterm=incoterm, delivery_place=rules.text(given.get("delivery_place"), "delivery_place", 200),
                delivery_by=rules.day(given.get("delivery_by"), "delivery_by"), terms=q["terms"],
                deposit_invoice=as_uuid(q["deposit_invoice"], "quote"), deposit_token=q["deposit_token"] or "",
                balance_invoice=as_uuid(q["balance_invoice"], "quote"), balance_token=q["balance_token"] or "",
                made_by=ctx.actor.id, created_at=now(), stage=e.CONFIRMED,
                timeline=[{"stage": e.AGREED, "at": at, "by": str(ctx.actor.id), "note": f"From {q['number']}"},
                          {"stage": e.CONFIRMED, "at": at, "by": str(ctx.actor.id), "note": ""}])
    store().trades.add(x)
    ctx.emit(Moved(trade=x.id, container=x.container_id, reference=x.reference, title=x.title, person=x.person_id,
                   made_by=x.made_by, stage=e.CONFIRMED, note=f"From {q['number']}"))
    ctx.changed("trades.trade", resource=x.id)
    return x


def order(ctx: Context, key: Any, po_number: str) -> e.Trade:
    x = trade(ctx, key, lock=True, person=ctx.actor.id)
    x.po_number = rules.text(po_number, "po_number", 60)
    _step(ctx, x, e.ORDERED, x.po_number)
    return x


def _invoice(ctx: Context, x: e.Trade, part: str, amount: Decimal, due: Any, what: str) -> dict[str, Any]:
    return billing.bill(ctx, {"customer": x.person_id, "currency": x.currency, "due_date": due,
                              "lines": [{"description": what, "quantity": "1", "unit_price": str(amount)}],
                              "notes": f"{x.reference}: {x.title}" + (f" (PO {x.po_number})" if x.po_number else ""),
                              "source_type": e.SOURCE, "source_id": f"{x.id}:{part}"})


def confirm(ctx: Context, key: Any) -> e.Trade:
    x = trade(ctx, key, lock=True)
    if x.stage != e.ORDERED:
        raise Refused("trade_not_at_that_stage")
    rest = x.total - x.deposit
    if x.deposit > 0:
        made = _invoice(ctx, x, "deposit", x.deposit, today(ctx), f"Deposit: {x.title} ({x.reference})")
        x.deposit_invoice, x.deposit_token = as_uuid(made["id"], "invoice"), str(made.get("token") or "")
    if rest > 0:
        due = x.delivery_by or today(ctx) + timedelta(days=int(ctx.settings("trades.balance_days") or 30))
        made = _invoice(ctx, x, "balance", rest, max(due, today(ctx)),
                        f"{'Balance' if x.deposit > 0 else 'Payment'}: {x.title} ({x.reference})")
        x.balance_invoice, x.balance_token = as_uuid(made["id"], "invoice"), str(made.get("token") or "")
    _step(ctx, x, e.CONFIRMED)
    return x


def prepare(ctx: Context, key: Any, note: str) -> e.Trade:
    x = trade(ctx, key, lock=True)
    _step(ctx, x, e.PREPARING, rules.text(note, "note", 500))
    return x


def inspect(ctx: Context, key: Any, found: Any, note: str) -> e.Trade:
    x = trade(ctx, key, lock=True)
    x.inspection = rules.details(found, "inspection")
    _step(ctx, x, e.INSPECTED, rules.text(note, "note", 500))
    return x


def dispatch(ctx: Context, key: Any, shipment: Any, note: str) -> e.Trade:
    x = trade(ctx, key, lock=True)
    if e.DISPATCHED not in e.NEXT[x.stage]:
        raise Refused("trade_not_at_that_stage")
    x.shipment = rules.details(shipment, "shipment")
    if x.lot_id is not None:
        source = goods()
        if source is None:
            raise Refused("trade_goods_unavailable")
        source.dispatched(ctx, x.lot_id, x.quantity, x.reference, x.shipment)
    _step(ctx, x, e.DISPATCHED, rules.text(note, "note", 500))
    return x


def paid_so_far(x: e.Trade) -> Decimal:
    out = ZERO
    for invoice in (x.deposit_invoice, x.balance_invoice):
        found = billing.invoice(invoice) if invoice else None
        if found:
            out += Decimal(str(found["amount_paid"]))
    return out


def deliver(ctx: Context, key: Any, received: Any, note: str) -> e.Trade:
    x = trade(ctx, key, lock=True, person=ctx.actor.id)
    x.received = rules.details(received, "received")
    _step(ctx, x, e.DELIVERED, rules.text(note, "note", 500))
    if paid_so_far(x) >= x.total:
        _step(ctx, x, e.SETTLED)
    return x


def dispute(ctx: Context, key: Any, note: str) -> e.Trade:
    x = trade(ctx, key, lock=True, person=ctx.actor.id)
    if x.stage not in (e.DISPATCHED, e.DELIVERED, e.SETTLED):
        raise Refused("trade_not_at_that_stage")
    x.disputed, x.dispute_note = True, rules.text(note, "note", 1000, needed=True)
    store().trades.save(x)
    ctx.emit(Moved(trade=x.id, container=x.container_id, reference=x.reference, title=x.title, person=x.person_id,
                   made_by=x.made_by, stage="disputed", note=x.dispute_note))
    ctx.changed("trades.trade", resource=x.id)
    return x


def resolve(ctx: Context, key: Any, note: str) -> e.Trade:
    x = trade(ctx, key, lock=True)
    if not x.disputed:
        raise Refused("trade_not_disputed")
    x.disputed = False
    x.timeline.append({"stage": "resolved", "at": now().isoformat(), "by": str(ctx.actor.id),
                       "note": rules.text(note, "note", 1000, needed=True)})
    store().trades.save(x)
    ctx.changed("trades.trade", resource=x.id)
    return x


def close(ctx: Context, key: Any, note: str) -> e.Trade:
    x = trade(ctx, key, lock=True)
    if x.disputed:
        raise Refused("trade_disputed")
    _step(ctx, x, e.CLOSED, rules.text(note, "note", 500))
    return x


def cancel(ctx: Context, key: Any, reason: str, *, buyer: bool = False) -> e.Trade:
    """Before dispatch: unpaid invoices called off, what was paid sent back where the provider can, else noted."""
    x = trade(ctx, key, lock=True, person=ctx.actor.id if buyer else None)
    if x.stage not in e.CANCELLABLE or (buyer and x.stage not in (e.AGREED, e.ORDERED)):
        raise Refused("trade_not_cancellable")
    reason = rules.text(reason, "reason", 300, needed=True)
    if x.quote_id is not None:  # its money is the quote's: the place withdraws the quote to call it off
        x.note = reason + " Its invoices belong to the quote: withdraw the quote to call them off."
        _step(ctx, x, e.CANCELLED, x.note)
        return x
    by_hand = ZERO
    for invoice in (x.deposit_invoice, x.balance_invoice):
        if not invoice:
            continue
        found = billing.invoice(invoice)
        got = Decimal(str(found["amount_paid"])) if found else ZERO
        if got == 0:
            billing.void(ctx, invoice, reason)
            continue
        can = Decimal(str(billing.refundable(ctx, invoice) or 0))
        if can > 0:
            billing.refund(ctx, invoice, min(can, got), f"{x.reference} cancelled")
        by_hand += got - min(can, got)
    x.note = reason + (f" Give back {by_hand} {x.currency} by hand." if by_hand > 0 else "")
    _step(ctx, x, e.CANCELLED, x.note)
    return x


def quote_invoice_paid(ctx: Context, invoice: UUID) -> None:
    x = store().trades.by_invoice(invoice)
    if x is not None and x.quote_id is not None:
        if x.stage == e.DELIVERED and paid_so_far(x) >= x.total:
            _step(ctx, x, e.SETTLED)
        else:
            ctx.changed("trades.trade", resource=x.id)


def invoice_paid(ctx: Context, source: str) -> None:
    raw, _, _part = source.partition(":")
    x = store().trades.locked(as_uuid(raw, "trade") or UUID(int=0))
    if x is None:
        return
    if x.stage == e.DELIVERED and paid_so_far(x) >= x.total:
        _step(ctx, x, e.SETTLED)
    else:
        ctx.changed("trades.trade", resource=x.id)


def lot_recalled(ctx: Context, place: UUID, lots: list[UUID], code: str, reason: str) -> list[e.Trade]:
    """A lot was recalled: every trade for goods from it, or from a lot made from it, notes it and tells its people.
    Nothing else changes; what to do (hold, take back, refund) is the seller's call."""
    hit = store().trades.from_lots(place, lots)
    note = f"Recalled: lot {code}. {reason}"[:500]
    for x in hit:
        x.timeline.append({"stage": x.stage, "at": now().isoformat(), "by": str(ctx.actor.id) if ctx.actor else "",
                           "note": note})
        store().trades.save(x)
        ctx.emit(Recalled(trade=x.id, container=x.container_id, reference=x.reference, title=x.title,
                          person=x.person_id, made_by=x.made_by, code=code, reason=reason))
        ctx.changed("trades.trade", resource=x.id)
    return hit
