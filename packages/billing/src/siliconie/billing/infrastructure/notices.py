"""Telling customers and the people who issued invoices what happened, through notifications. Types start with
``billing.``, so people can mute them."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.notifications.interface import api as notifications

MINE = "/invoices/{id}"  # where a customer sees an invoice
ISSUED = "/places/{place}/invoices/{id}"  # where the place sees it


def _tell(ctx: Context, who: UUID | None, kind: str, title: str, body: str, link: str, event: Any) -> None:
    if who is not None:
        notifications.notify(ctx, [who], f"billing.{kind}", title, body=body, link=link, container=event.container)


def _mine(event: Any) -> str:
    return MINE.format(id=event.invoice)


def _theirs(event: Any) -> str:
    return ISSUED.format(place=event.container, id=event.invoice)


@on("billing.invoice.issued")
def issued(ctx: Context, event: Any) -> None:
    _tell(ctx, event.customer, "invoice_issued", _("Invoice %(number)s") % {"number": event.number},
          _("%(total)s %(currency)s, due %(due)s.") % {"total": event.total, "currency": event.currency,
                                                       "due": event.due_date}, _mine(event), event)


@on("billing.invoice.voided")
def voided(ctx: Context, event: Any) -> None:
    _tell(ctx, event.customer, "invoice_voided", _("Invoice %(number)s cancelled") % {"number": event.number},
          event.reason, _mine(event), event)


@on("billing.payment.changed")
def payment_changed(ctx: Context, event: Any) -> None:
    what = {"amount": event.amount, "currency": event.currency, "number": event.number}
    if event.status == "reported":
        _tell(ctx, event.issuer, "payment_to_confirm", _("Payment to confirm"),
              _("The customer says they paid %(amount)s %(currency)s on %(number)s. Confirm it once it arrives.")
              % what, _theirs(event), event)
    elif event.status in ("received", "verified") and event.previous in ("", "reported", "initiated"):
        _tell(ctx, event.customer, "payment_received", _("Payment received"),
              _("%(amount)s %(currency)s was received for %(number)s. Thank you.") % what, _mine(event), event)
        if event.previous == "initiated":
            _tell(ctx, event.issuer, "money_in", _("Money in"),
                  _("%(amount)s %(currency)s was paid online on %(number)s.") % what, _theirs(event), event)
    elif event.status == "failed":
        _tell(ctx, event.customer, "payment_failed", _("Payment did not go through"),
              _("Your payment of %(amount)s %(currency)s for %(number)s did not go through.") % what,
              _mine(event), event)


@on("billing.instalment.due_soon")
def due_soon(ctx: Context, event: Any) -> None:
    _tell(ctx, event.customer, "due_soon", _("%(label)s due soon") % {"label": event.label},
          _("%(amount)s %(currency)s on %(number)s is due on %(due)s.") % {
              "amount": event.outstanding, "currency": event.currency, "number": event.number,
              "due": event.due_date}, _mine(event), event)


@on("billing.instalment.overdue")
def overdue(ctx: Context, event: Any) -> None:
    what = {"amount": event.outstanding, "currency": event.currency, "number": event.number,
            "label": event.label, "due": event.due_date}
    _tell(ctx, event.customer, "overdue", _("Payment overdue"),
          _("%(label)s of %(number)s (%(amount)s %(currency)s) was due on %(due)s.") % what, _mine(event), event)
    _tell(ctx, event.issuer, "overdue", _("%(number)s is overdue") % what,
          _("%(label)s (%(amount)s %(currency)s) was due on %(due)s.") % what, _theirs(event), event)


LISTENERS = [issued, voided, payment_changed, due_soon, overdue]
