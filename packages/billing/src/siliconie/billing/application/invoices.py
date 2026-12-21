"""Invoices: draft, change, issue and void them, and keep what they are paid up to date.

A draft may be changed or deleted. Issuing gives it its number (``<prefix>-<year>-<0001>``, the prefix from the
place's settings), fixes its schedule, and plans reminders for each instalment. Once issued, only payments change
it; voiding cancels it, and is refused while counted payments remain on it.
"""
from __future__ import annotations

import secrets
from datetime import timedelta
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.identity.interface import api as identity
from siliconie.kernel import Conflict, Context, NotFound, jobs, new_id

from ..domain import entities as e
from ..domain import rules
from . import events as ev
from .ports import now, refusals, require_entitled, store, today, zone

REMIND = "billing.instalment.remind"
OVERDUE = "billing.instalment.overdue"
CREATE = "billing.invoice.create"

FIELDS = ("currency", "lines", "customer", "customer_place", "customer_name", "customer_email", "customer_phone",
          "issue_date", "due_date", "notes", "terms", "schedule", "source_type", "source_id", "discount",
          "discount_note")


def find(ctx: Context, invoice_id: UUID) -> e.Invoice:
    """An invoice of the place in ``ctx``."""
    inv = store().invoices.get(invoice_id)
    if inv is None or inv.container_id != ctx.container.id:
        raise NotFound(code="invoice_not_found")
    return inv


def _draft(ctx: Context, invoice_id: UUID) -> e.Invoice:
    inv = find(ctx, invoice_id)
    if inv.status != e.DRAFT:
        raise Conflict(code="invoice_not_draft")
    return inv


def _apply(ctx: Context, inv: e.Invoice, given: dict[str, Any]) -> None:
    """Change a draft by what was given (a missing key keeps its value)."""
    with refusals():
        if "currency" in given:
            inv.currency = rules.currency(given["currency"])
        if "lines" in given:
            found = rules.lines(given["lines"])
            inv.lines = [rules.stored(x) for x in found]
            inv.subtotal, inv.tax_total, _ = rules.totals(found)
        if "discount" in given:
            inv.discount = rules.discount(given["discount"], inv.subtotal + inv.tax_total)
        if "discount_note" in given:
            inv.discount_note = rules.text(given["discount_note"], "discount_note", 200)
        if "lines" in given or "discount" in given:
            inv.discount = min(inv.discount, inv.subtotal + inv.tax_total)
            inv.total = inv.subtotal + inv.tax_total - inv.discount
        if "customer" in given:
            inv.customer_id = given["customer"]
            if inv.customer_id is not None and identity.actor(inv.customer_id) is None:
                raise rules.Rejected("customer", "customer_not_found")
        if "customer_place" in given:
            inv.customer_place = given["customer_place"]
            place = containers.container_of(inv.customer_place) if inv.customer_place is not None else None
            if inv.customer_place is not None and (place is None or not place.active
                                                   or place.id == inv.container_id):
                raise rules.Rejected("customer_place", "customer_not_found")
        if inv.customer_id is not None and inv.customer_place is not None:
            raise rules.Rejected("customer_place", "customer_person_or_place")
        name = given.get("customer_name", inv.customer_name)
        if inv.customer_place is not None and not name:
            name = containers.names([inv.customer_place]).get(inv.customer_place, "")
        if inv.customer_id is not None and not name:
            found_person = identity.actor(inv.customer_id)
            name = found_person.display_name if found_person else ""
        inv.customer_name, inv.customer_email, inv.customer_phone = rules.customer(
            name, given.get("customer_email", inv.customer_email), given.get("customer_phone", inv.customer_phone))
        for key in ("issue_date", "due_date"):
            if key in given:
                setattr(inv, key, given[key])
        rules.dates(inv.issue_date, inv.due_date)
        if "notes" in given:
            inv.notes = rules.text(given["notes"], "notes", 4000)
        if "terms" in given:
            inv.terms = rules.text(given["terms"], "terms", 4000)
        if "schedule" in given:
            inv.schedule = list(given["schedule"] or [])
        if "source_type" in given:
            inv.source_type = rules.text(given["source_type"], "source_type", 60)
        if "source_id" in given:
            inv.source_id = rules.text(given["source_id"], "source_id", 64)
        if inv.schedule:  # check it adds up now, not only when issuing
            rules.schedule(inv.total, inv.schedule, inv.due_date or today(ctx))


def by_hand(inv: e.Invoice) -> None:
    """Refuse where the package the invoice bills for keeps its payments."""
    if inv.managed:
        raise Conflict(code="invoice_managed")


def create(ctx: Context, given: dict[str, Any], *, managed: bool = False) -> e.Invoice:
    require_entitled(ctx, CREATE)
    at = now()
    inv = e.Invoice(id=new_id(), container_id=ctx.container.id, currency="", created_by=ctx.actor.id,
                    managed=managed,
                    created_at=at, updated_at=at)
    _apply(ctx, inv, given)
    store().invoices.add(inv)
    return inv


def update(ctx: Context, invoice_id: UUID, given: dict[str, Any]) -> e.Invoice:
    inv = _draft(ctx, invoice_id)
    _apply(ctx, inv, given)
    inv.updated_at = now()
    store().invoices.save(inv)
    return inv


def delete(ctx: Context, invoice_id: UUID) -> None:
    store().invoices.delete(_draft(ctx, invoice_id).id)


def issue(ctx: Context, invoice_id: UUID) -> e.Invoice:
    require_entitled(ctx, CREATE)
    s = store()
    inv = s.invoices.locked(invoice_id)
    if inv is None or inv.container_id != ctx.container.id:
        raise NotFound(code="invoice_not_found")
    if inv.status != e.DRAFT:
        raise Conflict(code="invoice_not_draft")
    if not inv.lines or inv.total <= 0:
        raise Conflict(code="invoice_empty")
    at = now()
    inv.issue_date = inv.issue_date or today(ctx)
    inv.due_date = inv.due_date or inv.issue_date
    with refusals():
        rules.dates(inv.issue_date, inv.due_date)
        parts = rules.schedule(inv.total, inv.schedule, inv.due_date)
    year = inv.issue_date.year
    prefix = str(ctx.settings("billing.number_prefix"))
    inv.number = rules.number(prefix, year, s.invoices.next_number(inv.container_id, year))
    inv.status, inv.issued_at, inv.updated_at = e.ISSUED, at, at
    inv.token = secrets.token_urlsafe(24)
    s.invoices.save(inv)
    items = [e.Instalment(id=new_id(), invoice_id=inv.id, seq=n + 1, label=label, due_date=due, amount=value)
             for n, (label, due, value) in enumerate(parts)]
    s.instalments.replace(inv.id, items)
    _plan_reminders(ctx, inv, items)
    ctx.emit(ev.InvoiceIssued(invoice=inv.id, container=inv.container_id, number=inv.number, total=str(inv.total),
                              currency=inv.currency, customer=inv.customer_id, due_date=inv.due_date.isoformat(),
                              source_type=inv.source_type, source_id=inv.source_id))
    return inv


def _plan_reminders(ctx: Context, inv: e.Invoice, items: list[e.Instalment]) -> None:
    from datetime import datetime, time

    days = int(ctx.settings("billing.remind_days"))
    at, here = now(), zone(ctx)
    for i in items:
        morning = datetime.combine(i.due_date, time(6), tzinfo=here)  # six in the morning where the place is
        if days and morning - timedelta(days=days) > at:
            jobs.schedule(REMIND, {"id": str(i.id)}, container=inv.container_id, at=morning - timedelta(days=days),
                          key=f"billing:remind:{i.id}")
        jobs.schedule(OVERDUE, {"id": str(i.id)}, container=inv.container_id,
                      at=max(at, morning + timedelta(days=1)), key=f"billing:overdue:{i.id}")


def void(ctx: Context, invoice_id: UUID, reason: str, *, hand: bool = False) -> e.Invoice:
    s = store()
    inv = s.invoices.locked(invoice_id)
    if inv is None or inv.container_id != ctx.container.id:
        raise NotFound(code="invoice_not_found")
    if hand:
        by_hand(inv)
    if inv.status in (e.DRAFT, e.VOID):
        raise Conflict(code="invoice_not_open" if inv.status == e.VOID else "invoice_not_draft")
    if any(p.counted for p in s.payments.of(inv.id)):
        raise Conflict(code="invoice_has_payments")
    with refusals():
        inv.void_reason = rules.text(reason, "reason", 500, required=True)
    _call_off_requests(ctx, inv)
    at = now()
    inv.status, inv.voided_at, inv.updated_at = e.VOID, at, at
    s.invoices.save(inv)
    ctx.emit(ev.InvoiceVoided(invoice=inv.id, container=inv.container_id, number=inv.number,
                              customer=inv.customer_id, reason=inv.void_reason))
    return inv


def _call_off_requests(ctx: Context, inv: e.Invoice) -> None:
    """A voided invoice's Pay For Me requests still collecting are called off, and their contributors refunded."""
    from siliconie.paylink.interface import api as paylink

    from . import paying

    for p in store().payments.of(inv.id):
        if p.method == e.PAY_FOR_ME and p.status == e.INITIATED:
            paying.give_up(ctx, p.id, "The invoice was called off.")
            if p.reference:
                paylink.call_off(ctx, p.reference, "invoice_void")


def waive(ctx: Context, instalment_id: UUID) -> e.Invoice:
    """Forgive what is left of an instalment: the invoice's total stays, and it is paid once the rest is."""
    s = store()
    i = s.instalments.get(instalment_id)
    inv = s.invoices.locked(i.invoice_id) if i is not None else None
    if inv is None or inv.container_id != ctx.container.id:
        raise NotFound(code="instalment_not_found")
    by_hand(inv)
    if not inv.is_open:
        raise Conflict(code="invoice_not_open")
    if i.status in (e.PAID, e.WAIVED):
        raise Conflict(code="instalment_settled")
    i.status = e.WAIVED
    s.instalments.save(i)
    return recompute(ctx, inv)


def recompute(ctx: Context, inv: e.Invoice) -> e.Invoice:
    """Work out what the invoice and each instalment have been paid, from its counted payments. Waived amounts count
    as settled. Emits ``billing.invoice.paid`` when it becomes paid."""
    s = store()
    items = s.instalments.of(inv.id)
    paid = rules.allocate(items, s.payments.of(inv.id))
    for i in items:
        i.paid = paid[i.id]
        i.status = rules.instalment_status(i)
        s.instalments.save(i)
    was = inv.status
    inv.amount_paid = sum((p.amount for p in s.payments.of(inv.id) if p.counted), e.ZERO)
    inv.waived = sum((i.amount for i in items if i.status == e.WAIVED), e.ZERO)
    inv.status = rules.invoice_status(inv)
    if inv.status == e.PAID and was != e.PAID:
        inv.paid_at = now()
    elif inv.status != e.PAID:
        inv.paid_at = None
    inv.updated_at = now()
    s.invoices.save(inv)
    if inv.status == e.PAID and was != e.PAID:
        ctx.emit(ev.InvoicePaid(invoice=inv.id, container=inv.container_id, number=inv.number, total=str(inv.total),
                                currency=inv.currency, customer=inv.customer_id, source_type=inv.source_type,
                                source_id=inv.source_id))
    return inv


def mine(ctx: Context, before: str | None, limit: int) -> list[e.Invoice]:
    return store().invoices.of_customer(ctx.actor.id, before, limit)


def of_mine(ctx: Context, invoice_id: UUID) -> e.Invoice:
    """An issued invoice to the signed-in person, from any place."""
    inv = store().invoices.get(invoice_id)
    if inv is None or inv.customer_id != ctx.actor.id or inv.status == e.DRAFT:
        raise NotFound(code="invoice_not_found")
    return inv


def received(ctx: Context, before: str | None, limit: int, *, unpaid: bool = False) -> list[e.Invoice]:
    """Invoices other places sent the place in ``ctx``."""
    return store().invoices.of_place(ctx.container.id, before, limit, unpaid=unpaid)


def of_ours(ctx: Context, invoice_id: UUID) -> e.Invoice:
    """An issued invoice to the place in ``ctx``."""
    inv = store().invoices.get(invoice_id)
    if inv is None or inv.customer_place != ctx.container.id or inv.status == e.DRAFT:
        raise NotFound(code="invoice_not_found")
    return inv


def by_token(token: str) -> e.Invoice:
    inv = store().invoices.by_token((token or "").strip()) if token else None
    if inv is None or inv.status == e.DRAFT:
        raise NotFound(code="invoice_not_found")
    return inv


def claimable(inv: e.Invoice, person: UUID | None) -> bool:
    """Whether a signed-in person may keep an invoice among theirs: it is made out to an address they proved, and
    to nobody on the platform yet. Asking reveals nothing about anyone else's account."""
    if person is None or inv.customer_id is not None or inv.customer_place is not None or not inv.customer_email:
        return False
    return inv.customer_email in {m.lower() for m in identity.verified_emails(person)}


def claim(token: str, person: UUID) -> e.Invoice:
    """Keep an invoice from its link among your invoices, where it was made out to your proved email address."""
    inv = by_token(token)
    if inv.customer_id == person:
        return inv
    if not claimable(inv, person):
        raise Conflict(code="invoice_not_yours")
    inv = store().invoices.locked(inv.id)
    inv.customer_id, inv.updated_at = person, now()
    store().invoices.save(inv)
    return inv
