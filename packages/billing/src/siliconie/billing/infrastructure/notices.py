"""Telling customers and the people who issued invoices what happened, through notifications. Types start with
``billing.``, so people can mute them."""
from __future__ import annotations

from dataclasses import replace
from typing import Any
from uuid import UUID

from django.utils.translation import gettext as _

from siliconie.container.interface import api as containers
from siliconie.kernel import ActorRef, Context, allowed, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications

from ..application.ports import store

MINE = "/invoices/{id}"  # where a customer sees an invoice
PAY = "billing.received.pay"
ISSUED = "/places/{place}/invoices/{id}"  # where the place sees it


def _tell(ctx: Context, who: UUID | None, kind: str, title: str, body: str, link: str, event: Any) -> None:
    if who is not None:
        notifications.notify(ctx, [who], f"billing.{kind}", title, body=body, link=link, container=event.container)


def _payers(place: UUID) -> list[UUID]:
    """Who pays what a place is billed."""
    with system_context(place) as there:
        return [p for p in containers.member_ids(place)
                if allowed(replace(there, actor=ActorRef(p, "person", assurance=2)), PAY)]


def _customer(ctx: Context, event: Any, kind: str, title: str, body: str) -> None:
    """The person billed, or those who pay for the place billed."""
    inv = store().invoices.get(event.invoice)
    if _managed(event):
        return
    if inv is None or inv.customer_place is None:
        _tell(ctx, event.customer, kind, title, body, _mine(event), event)
        return
    with system_context(inv.customer_place) as there:
        notifications.notify(there, _payers(inv.customer_place), f"billing.{kind}", title, body=body,
                             container=inv.customer_place)


def _managed(event: Any) -> bool:
    """The package it bills for tells both sides itself."""
    inv = store().invoices.get(event.invoice)
    return inv is not None and inv.managed


def _mine(event: Any) -> str:
    return MINE.format(id=event.invoice)


def _theirs(event: Any) -> str:
    return ISSUED.format(place=event.container, id=event.invoice)


@on("billing.invoice.issued")
def issued(ctx: Context, event: Any) -> None:
    _customer(ctx, event, "invoice_issued", _("Invoice %(number)s") % {"number": event.number},
              _("%(total)s %(currency)s, due %(due)s.") % {"total": event.total, "currency": event.currency,
                                                           "due": event.due_date})


@on("billing.invoice.voided")
def voided(ctx: Context, event: Any) -> None:
    _customer(ctx, event, "invoice_voided", _("Invoice %(number)s cancelled") % {"number": event.number},
              event.reason)


@on("billing.payment.changed")
def payment_changed(ctx: Context, event: Any) -> None:
    what = {"amount": event.amount, "currency": event.currency, "number": event.number}
    if _managed(event):
        return
    if event.status == "reported":
        _tell(ctx, event.issuer, "payment_to_confirm", _("Payment to confirm"),
              _("The customer says they paid %(amount)s %(currency)s on %(number)s. Confirm it once it arrives.")
              % what, _theirs(event), event)
    elif event.status in ("received", "verified") and event.previous in ("", "reported", "initiated"):
        _customer(ctx, event, "payment_received", _("Payment received"),
                  _("%(amount)s %(currency)s was received for %(number)s. Thank you.") % what)
        if event.previous == "initiated":
            _tell(ctx, event.issuer, "money_in", _("Money in"),
                  _("%(amount)s %(currency)s was paid online on %(number)s.") % what, _theirs(event), event)
    elif event.status == "failed":
        _customer(ctx, event, "payment_failed", _("Payment did not go through"),
                  _("Your payment of %(amount)s %(currency)s for %(number)s did not go through.") % what)


@on("billing.instalment.due_soon")
def due_soon(ctx: Context, event: Any) -> None:
    _customer(ctx, event, "due_soon", _("%(label)s due soon") % {"label": event.label},
              _("%(amount)s %(currency)s on %(number)s is due on %(due)s.") % {
                  "amount": event.outstanding, "currency": event.currency, "number": event.number,
                  "due": event.due_date})


@on("billing.instalment.overdue")
def overdue(ctx: Context, event: Any) -> None:
    if _managed(event):
        return
    what = {"amount": event.outstanding, "currency": event.currency, "number": event.number,
            "label": event.label, "due": event.due_date}
    _customer(ctx, event, "overdue", _("Payment overdue"),
              _("%(label)s of %(number)s (%(amount)s %(currency)s) was due on %(due)s.") % what)
    _tell(ctx, event.issuer, "overdue", _("%(number)s is overdue") % what,
          _("%(label)s (%(amount)s %(currency)s) was due on %(due)s.") % what, _theirs(event), event)


LISTENERS = [issued, voided, payment_changed, due_soon, overdue]
