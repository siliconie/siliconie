"""Booking payments: every payment that succeeds here becomes an entry, once.

The money side is the account its method lands in (mobile money, else the bank). The other side is the account the
purpose's own package fixed (``finance.purpose``), if it did; otherwise the account finance asked for it against,
when it went through finance; otherwise the one the setting ``finance.purpose_accounts`` names for the payment's
purpose (such as ``{"school.fee": "4200"}``), else sales for money in, payments sent for money out, and refunds
given for money given back. A payment in another currency than the book's is not booked.
"""
from __future__ import annotations

import logging
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, on

from ..domain import rules
from ..domain.entities import BOOKED, FAILED, PAYMENTS, PAYOUTS, REFUNDS, SALES, Account
from . import books, entries
from .ports import fixed_role, store

log = logging.getLogger("siliconie.finance")

PURPOSE_ACCOUNTS = "finance.purpose_accounts"
DEFAULT_ROLE = {"charge": SALES, "payout": PAYOUTS, "refund": REFUNDS}
LABEL = {"charge": "Payment received", "payout": "Payment sent", "refund": "Refund given"}


def _other(ctx: Context, event: Any, request) -> Account:
    role = fixed_role(event.purpose)
    if role:
        return books.by_role(ctx, role)
    if request is not None:
        found = store().accounts.get(request.account_id)
        if found is not None:
            return found
    chosen = ctx.settings(PURPOSE_ACCOUNTS)
    code = chosen.get(event.purpose) if isinstance(chosen, dict) and event.purpose else None
    if code:
        found = books.by_code(ctx, str(code))
        if found is not None:
            return found
    return books.by_role(ctx, DEFAULT_ROLE.get(event.kind, SALES))


def _request_of(event: Any):
    s = store()
    found = s.requests.by_payment(event.payment)
    if found is None and event.purpose == "finance.money" and event.reference:
        try:
            found = s.requests.get(UUID(event.reference))
        except ValueError:
            found = None
    return found


@on("payments.payment.succeeded")
def payment_succeeded(ctx: Context, event: Any) -> None:
    if getattr(event, "test", False):
        return  # a test payment moved no money
    s = store()
    if s.entries.by_source(ctx.container.id, PAYMENTS, str(event.payment)) is not None:
        return  # booked already: events come at least once
    book = books.ensure(ctx)
    if event.currency != book.currency:
        log.warning("a payment in %s was not booked in a book kept in %s", event.currency, book.currency)
        return
    request = _request_of(event)
    method = getattr(event, "method", "") or "mobile_money"
    memo = (request.memo if request and request.memo else LABEL.get(event.kind, "Payment"))
    lines = rules.payment_lines(event.kind, Decimal(event.amount), books.by_role(ctx, rules.money_role(method)),
                                _other(ctx, event, request), memo)
    entry = entries.post(ctx, lines, memo, source=PAYMENTS, source_ref=str(event.payment))
    if request is not None:
        request.status, request.entry_id = BOOKED, entry.id
        s.requests.save(request)


@on("payments.payment.failed")
def payment_failed(ctx: Context, event: Any) -> None:
    request = _request_of(event)
    if request is not None and request.status != BOOKED:
        request.status = FAILED
        store().requests.save(request)


LISTENERS = [payment_succeeded, payment_failed]
