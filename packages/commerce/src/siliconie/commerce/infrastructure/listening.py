"""What commerce does when billing says an order's invoice is paid, and telling buyers and sellers how their orders
go, through notifications. Types start with ``commerce.``, so people can mute them."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications
from siliconie.payments.interface import api as payments

from ..application import after, orders
from ..domain import entities as e

SELLERS = {"owner", "manager", "seller"}
MINE = "/orders/{order}"  # where a buyer sees an order
THEIRS = "/places/{place}/orders/{order}"  # where the place sees it


@on("billing.invoice.paid")
def invoice_paid(ctx: Context, event: Any) -> None:
    if event.source_type == e.ORDER and event.source_id:
        with system_context(event.container) as there:
            orders.pay(there, event.source_id)


@on("billing.payment.changed")
def others_asked(ctx: Context, event: Any) -> None:
    """An order's buyer asked others to pay (Pay For Me): hold the order while they do; if the request closes
    without its goal, the buyer has the usual time to pay another way."""
    from siliconie.billing.interface import api as billing

    if event.method != "pay_for_me" or event.status not in ("initiated", "failed"):
        return
    found = billing.invoice(event.invoice)
    if not found or found.get("source_type") != e.ORDER or not found.get("source_id"):
        return
    with system_context(event.container) as there:
        if event.status == "initiated" and not event.previous:
            orders.others_pay(there, found["source_id"])
        elif event.status == "failed" and event.previous == "initiated":
            orders.others_gave_up(there, found["source_id"], billing.waiting_for_others(event.invoice))


def _refund_answered(event: Any, succeeded: bool) -> None:
    if event.kind == "refund":
        with system_context(event.container) as there:
            found = None if succeeded else payments.payment(there, event.payment)
            after.settle_refund(there, event.payment, succeeded, (found or {}).get("detail") or "")


@on("payments.payment.succeeded")
def refund_succeeded(ctx: Context, event: Any) -> None:
    _refund_answered(event, True)


@on("payments.payment.failed")
def refund_failed(ctx: Context, event: Any) -> None:
    _refund_answered(event, False)


def _sellers(place: UUID) -> list[UUID]:
    from siliconie.authority.interface import api as authority
    from siliconie.container.interface import api as containers

    return [p for p in containers.member_ids(place, limit=2000) if SELLERS & set(authority.roles_of(p, place))]


def _buyer(ctx: Context, event: Any, kind: str, title: str, body: str = "") -> None:
    notifications.notify(ctx, [event.buyer], f"commerce.{kind}", title, body=body,
                         link=MINE.format(order=event.order), container=event.container)


def _place(ctx: Context, event: Any, kind: str, title: str, body: str = "") -> None:
    people = _sellers(event.container)
    if people:
        notifications.notify(ctx, people, f"commerce.{kind}", title, body=body,
                             link=THEIRS.format(place=event.container, order=event.order), container=event.container)


@on("commerce.order.paid")
def paid(ctx: Context, event: Any) -> None:
    _buyer(ctx, event, "order_paid", _("Paid: order %(number)s") % {"number": event.number})
    _place(ctx, event, "order_new", _("New order %(number)s") % {"number": event.number},
           _("%(total)s %(currency)s, paid.") % {"total": event.total, "currency": event.currency})


@on("commerce.order.fulfilled")
def fulfilled(ctx: Context, event: Any) -> None:
    _buyer(ctx, event, "order_fulfilled", _("Order %(number)s is complete") % {"number": event.number})


@on("commerce.order.cancelled")
def cancelled(ctx: Context, event: Any) -> None:
    title = _("Order %(number)s was cancelled") % {"number": event.number}
    _buyer(ctx, event, "order_cancelled", title, event.reason)
    _place(ctx, event, "order_cancelled", title, event.reason)


@on("commerce.line.changed")
def line_changed(ctx: Context, event: Any) -> None:
    if event.status == e.READY:
        _buyer(ctx, event, "ready", _("Ready to collect: %(title)s") % {"title": event.title},
               _("Show your pickup code when you collect it."))
    elif event.status == e.FAILED:
        _place(ctx, event, "line_failed", _("Needs attention: %(title)s") % {"title": event.title})


@on("commerce.return.requested")
def return_requested(ctx: Context, event: Any) -> None:
    _place(ctx, event, "return_requested", _("Return asked on order %(number)s") % {"number": event.number})


@on("commerce.return.decided")
def return_decided(ctx: Context, event: Any) -> None:
    words = {e.APPROVED: _("Your return on order %(number)s was approved"),
             e.REJECTED: _("Your return on order %(number)s was refused"),
             e.REFUNDED: _("Your return on order %(number)s was refunded")}
    if event.status in words:
        _buyer(ctx, event, "return_decided", words[event.status] % {"number": event.number}, event.note)


@on("commerce.refund.recorded")
def refunded(ctx: Context, event: Any) -> None:
    _buyer(ctx, event, "refunded", _("Refund on order %(number)s") % {"number": event.number},
           _("%(amount)s %(currency)s was given back.") % {"amount": event.amount, "currency": event.currency})


LISTENERS = [invoice_paid, others_asked, refund_succeeded, refund_failed, paid, fulfilled, cancelled, line_changed,
             return_requested, return_decided, refunded]
