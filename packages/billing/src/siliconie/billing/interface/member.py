"""Billing for customers, at the platform's root (``member``): the invoices issued to them, from any place, and
telling a place they paid one. Paying online goes through the invoice's link (``billing.public.pay``)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Limit, command, query

from ..application import invoices, paying
from ..application.ports import store
from . import shapes

MEMBER = ["member"]
MINE = "billing.mine"
PERMISSIONS = [MINE]
REPORT_LIMIT = (Limit(10, 60, per="actor"), Limit(60, 3600, per="actor"))


@dataclass
class Page:
    before: str | None = None
    limit: int = 50


@query("billing.invoice.mine", permission=MINE, audiences=MEMBER)
def mine(ctx: Context, data: Page) -> dict[str, Any]:
    """Invoices issued to you, newest first."""
    n = max(1, min(data.limit, 100))
    rows = invoices.mine(ctx, data.before, n)
    return {"items": [{**shapes.brief(i), "from": shapes._issuer(i)} for i in rows],
            "next": str(rows[-1].id) if len(rows) >= n else None}


@dataclass
class ById:
    id: UUID


@query("billing.invoice.view", permission=MINE, audiences=MEMBER)
def view(ctx: Context, data: ById) -> dict[str, Any]:
    """An invoice issued to you, with its schedule and payments, and the ``token`` to pay it online with."""
    inv = invoices.of_mine(ctx, data.id)
    s = store()
    return shapes.invoice(inv, s.instalments.of(inv.id), s.payments.of(inv.id))


@dataclass
class Report:
    id: UUID
    method: str  # bank_transfer, cash, mobile_money, cheque, card_terminal or other
    amount: str | None = None  # empty: the whole balance
    instalment: UUID | None = None
    reference: str = ""  # such as the bank's transaction number
    note: str = ""


@command("billing.payment.report", permission=MINE, audiences=MEMBER, limits=REPORT_LIMIT)
def report(ctx: Context, data: Report) -> dict[str, Any]:
    """Tell the place you paid an invoice, such as by bank transfer. It counts once they confirm it."""
    p = paying.report(ctx, data.id, data.amount, data.method, instalment=data.instalment,
                      reference=data.reference, note=data.note)
    return shapes.payment(p)


OPERATIONS = [mine, view, report]
