"""Asking for prices, writing and sending quotes, and the buyer's answer; accepting bills through billing."""
from __future__ import annotations

from datetime import datetime, time, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.billing.interface import api as billing
from siliconie.kernel import Context, jobs, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Accepted, Changed
from .ports import as_uuid, now, store, today, zone

EXPIRE = "quotes.quote.expire"
ZERO = Decimal("0.00")


def ask(ctx: Context, key: Any, *, person: UUID | None = None) -> e.Ask:
    x = store().asks.get(as_uuid(key, "request") or UUID(int=0))
    if x is None or (person is None and x.container_id != ctx.container.id) or \
            (person is not None and x.person_id != person):
        raise Refused("no_such_quote_request")
    return x


def quote(ctx: Context, key: Any, *, lock: bool = False, person: UUID | None = None) -> e.Quote:
    k = as_uuid(key, "quote") or UUID(int=0)
    x = store().quotes.locked(k) if lock else store().quotes.get(k)
    if x is None:
        raise Refused("no_such_quote")
    if person is not None:
        if x.person_id != person or x.status == e.DRAFT:
            raise Refused("no_such_quote")
    elif x.container_id != ctx.container.id:
        raise Refused("no_such_quote")
    return x


def make_ask(ctx: Context, given: dict[str, Any]) -> e.Ask:
    needed_by = rules.day(given.get("needed_by"), "needed_by")
    if needed_by is not None and needed_by < today(ctx):
        raise Rejected("needed_by", "needed_by_passed")
    x = e.Ask(id=new_id(), container_id=ctx.container.id, person_id=ctx.actor.id,
              title=rules.text(given.get("title"), "title", 160, needed=True),
              details=str(given.get("details") or "")[:5000].strip(),
              quantity=rules.text(given.get("quantity"), "quantity", 40), unit=rules.text(given.get("unit"), "unit", 20),
              needed_by=needed_by, contact_name=rules.text(given.get("contact_name"), "contact_name", 120),
              contact_phone=rules.text(given.get("contact_phone"), "contact_phone", 30), created_at=now())
    store().asks.add(x)
    ctx.changed("quotes.request", resource=x.id)
    return x


def close_ask(ctx: Context, key: Any, reason: str, *, person: UUID | None = None) -> e.Ask:
    x = ask(ctx, key, person=person)
    if x.status != e.CLOSED:
        x.status, x.closed_reason = e.CLOSED, rules.text(reason, "reason", 300)
        store().asks.save(x)
        ctx.changed("quotes.request", resource=x.id)
    return x


def set_quote(ctx: Context, key: Any, given: dict[str, Any]) -> e.Quote:
    if key is None:
        req = ask(ctx, given["request"]) if given.get("request") else None
        if req is not None and req.status == e.CLOSED:
            raise Refused("quote_request_closed")
        person = req.person_id if req else as_uuid(given.get("person"), "person")
        if person is None:
            raise Rejected("person", "required")
        year = now().year
        x = e.Quote(id=new_id(), container_id=ctx.container.id, person_id=person, title="",
                    number=f"Q-{year}-{store().quotes.count(ctx.container.id, year) + 1:04d}",
                    request_id=req.id if req else None, currency=str(ctx.settings("quotes.currency") or "TZS"),
                    made_by=ctx.actor.id, created_at=now())
        x.title = req.title if req else ""
        new = True
    else:
        x, new = quote(ctx, key, lock=True), False
        if x.status != e.DRAFT:
            raise Refused("quote_not_a_draft")
    if "title" in given or new:
        x.title = rules.text(given.get("title", x.title), "title", 160, needed=True)
    if "lines" in given:
        x.lines = rules.lines(given["lines"], e.MOST_LINES)
    if "currency" in given:
        x.currency = rules.text(given["currency"], "currency", 3, needed=True).upper()
    if "deposit_percent" in given:
        pct = int(given["deposit_percent"])
        if not 0 <= pct <= 100:
            raise Rejected("deposit_percent", "out_of_range")
        x.deposit_percent = pct
    if "valid_until" in given:
        x.valid_until = rules.day(given["valid_until"], "valid_until")
    if "terms" in given:
        x.terms = str(given["terms"] or "")[:5000].strip()
    x.total = rules.total(x.lines)
    x.deposit = rules.share(x.total, x.deposit_percent)
    (store().quotes.add if new else store().quotes.save)(x)
    ctx.changed("quotes.quote", resource=x.id)
    return x


def _tell(ctx: Context, x: e.Quote) -> None:
    ctx.emit(Changed(quote=x.id, container=x.container_id, number=x.number, title=x.title, person=x.person_id,
                     made_by=x.made_by, status=x.status, note=x.note))


def send(ctx: Context, key: Any) -> e.Quote:
    x = quote(ctx, key, lock=True)
    if x.status != e.DRAFT:
        raise Refused("quote_not_a_draft")
    if not x.lines:
        raise Rejected("lines", "invalid_quote_lines")
    if x.valid_until is None:
        x.valid_until = today(ctx) + timedelta(days=int(ctx.settings("quotes.valid_days") or 14))
    if x.valid_until < today(ctx):
        raise Rejected("valid_until", "valid_until_passed")
    x.status, x.sent_at = e.SENT, now()
    store().quotes.save(x)
    if x.request_id:
        req = store().asks.get(x.request_id)
        if req is not None and req.status == e.OPEN:
            req.status = e.QUOTED
            store().asks.save(req)
    end = datetime.combine(x.valid_until + timedelta(days=1), time(0), tzinfo=zone(ctx))
    jobs.schedule(EXPIRE, {"id": str(x.id), "until": str(x.valid_until)}, container=x.container_id, at=end,
                  key=f"{EXPIRE}:{x.id}")
    _tell(ctx, x)
    ctx.changed("quotes.quote", resource=x.id)
    return x


def _invoice(ctx: Context, x: e.Quote, part: str, amount: Decimal, due: Any, what: str) -> dict[str, Any]:
    return billing.bill(ctx, {"customer": x.person_id, "currency": x.currency, "due_date": due,
                              "lines": [{"description": what, "quantity": "1", "unit_price": str(amount)}],
                              "notes": f"{x.number}: {x.title}", "source_type": e.SOURCE,
                              "source_id": f"{x.id}:{part}"})


def accept(ctx: Context, key: Any) -> e.Quote:
    x = quote(ctx, key, lock=True, person=ctx.actor.id)
    if x.status != e.SENT:
        raise Refused("quote_not_open")
    if x.valid_until is not None and x.valid_until < today(ctx):
        raise Refused("quote_ran_out")
    x.status, x.answered_at = e.ACCEPTED, now()
    rest = x.total - x.deposit
    if x.deposit > 0:
        made = _invoice(ctx, x, "deposit", x.deposit, today(ctx), f"Deposit: {x.title} ({x.number})")
        x.deposit_invoice, x.deposit_token = as_uuid(made["id"], "invoice"), str(made.get("token") or "")
    if rest > 0:
        due = today(ctx) + timedelta(days=int(ctx.settings("quotes.balance_days") or 14))
        made = _invoice(ctx, x, "balance", rest, due, f"{'Balance' if x.deposit > 0 else 'Payment'}: {x.title} "
                                                      f"({x.number})")
        x.balance_invoice, x.balance_token = as_uuid(made["id"], "invoice"), str(made.get("token") or "")
    if x.total == 0:
        x.status = e.PAID
    store().quotes.save(x)
    if x.request_id:
        req = store().asks.get(x.request_id)
        if req is not None and req.status != e.CLOSED:
            req.status, req.closed_reason = e.CLOSED, f"Accepted {x.number}"
            store().asks.save(req)
    ctx.emit(Accepted(quote=x.id, container=x.container_id, person=x.person_id, total=str(x.total),
                      currency=x.currency))
    _tell(ctx, x)
    ctx.changed("quotes.quote", resource=x.id)
    return x


def decline(ctx: Context, key: Any, reason: str) -> e.Quote:
    x = quote(ctx, key, lock=True, person=ctx.actor.id)
    if x.status != e.SENT:
        raise Refused("quote_not_open")
    x.status, x.answered_at, x.note = e.DECLINED, now(), rules.text(reason, "reason", 300)
    store().quotes.save(x)
    _tell(ctx, x)
    ctx.changed("quotes.quote", resource=x.id)
    return x


def paid_so_far(x: e.Quote) -> Decimal:
    out = ZERO
    for invoice in (x.deposit_invoice, x.balance_invoice):
        found = billing.invoice(invoice) if invoice else None
        if found:
            out += Decimal(str(found["amount_paid"]))
    return out


def withdraw(ctx: Context, key: Any, reason: str) -> e.Quote:
    """The place takes a quote back: a draft or a sent one simply ends; an accepted one is cancelled, its unpaid
    invoices called off and what was paid sent back where it can be (else noted to give back by hand)."""
    x = quote(ctx, key, lock=True)
    reason = rules.text(reason, "reason", 300)
    if x.status in (e.DRAFT, e.SENT):
        x.status, x.note = e.WITHDRAWN, reason
    elif x.status in (e.ACCEPTED, e.PAID):
        by_hand = ZERO
        for invoice in (x.deposit_invoice, x.balance_invoice):
            if not invoice:
                continue
            found = billing.invoice(invoice)
            got = Decimal(str(found["amount_paid"])) if found else ZERO
            if got == 0:
                billing.void(ctx, invoice, reason or "Quote cancelled")
                continue
            can = Decimal(str(billing.refundable(ctx, invoice) or 0))
            if can > 0:
                billing.refund(ctx, invoice, min(can, got), f"{x.number} cancelled")
            by_hand += got - min(can, got)
        x.status = e.CANCELLED
        x.note = reason + (f" Give back {by_hand} {x.currency} by hand." if by_hand > 0 else "")
    else:
        raise Refused("quote_not_open")
    store().quotes.save(x)
    _tell(ctx, x)
    ctx.changed("quotes.quote", resource=x.id)
    return x


def invoice_paid(ctx: Context, source: str) -> None:
    raw, _, part = source.partition(":")
    x = store().quotes.locked(as_uuid(raw, "quote") or UUID(int=0))
    if x is None or x.status != e.ACCEPTED:
        return
    if part == "deposit" and not x.deposit_paid:
        x.deposit_paid = True
        store().quotes.save(x)
    if paid_so_far(x) >= x.total:
        x.status = e.PAID
        store().quotes.save(x)
        _tell(ctx, x)
    ctx.changed("quotes.quote", resource=x.id)


def expire(ctx: Context, key: UUID, until: str) -> str:
    x = store().quotes.locked(key)
    if x is None or x.status != e.SENT or str(x.valid_until) != until:
        return "skipped"
    x.status = e.EXPIRED
    store().quotes.save(x)
    _tell(ctx, x)
    return "expired"
