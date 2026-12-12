"""Telling subscribers what happened to their subscriptions, through notifications. Types start with
``subscriptions.``, so people can mute them."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.notifications.interface import api as notifications

LINK = "/subscriptions"


def _tell(ctx: Context, event: Any, kind: str, title: str, body: str) -> None:
    notifications.notify(ctx, [event.subscriber], f"subscriptions.{kind}", title, body=body, link=LINK,
                         container=event.container)


@on("subscriptions.subscription.started")
def started(ctx: Context, event: Any) -> None:
    if event.status == "trialing":
        body = _("Your trial of %(plan)s has started.") % {"plan": event.plan_name}
    elif event.amount != "0.00":
        body = _("You are subscribed to %(plan)s: %(amount)s %(currency)s paid.") % {
            "plan": event.plan_name, "amount": event.amount, "currency": event.currency}
    else:
        body = _("You are subscribed to %(plan)s.") % {"plan": event.plan_name}
    _tell(ctx, event, "started", _("Subscription started"), body)


@on("subscriptions.subscription.renewed")
def renewed(ctx: Context, event: Any) -> None:
    _tell(ctx, event, "renewed", _("Subscription renewed"), _("%(plan)s renewed for %(amount)s %(currency)s.") % {
        "plan": event.plan_name, "amount": event.amount, "currency": event.currency})


@on("subscriptions.subscription.payment_failed")
def payment_failed(ctx: Context, event: Any) -> None:
    if event.will_cancel:
        return  # the cancellation says so
    _tell(ctx, event, "payment_failed", _("Payment failed"),
          _("We could not charge %(amount)s %(currency)s for %(plan)s. Add credit or pay now to keep it.") % {
              "plan": event.plan_name, "amount": event.amount, "currency": event.currency})


@on("subscriptions.subscription.canceled")
def canceled(ctx: Context, event: Any) -> None:
    why = {
        "payment_failed": _("%(plan)s was canceled: its payments failed too many times."),
        "period_end": _("%(plan)s has ended."),
        "by_manager": _("%(plan)s was canceled by the place."),
    }.get(event.reason, _("%(plan)s was canceled."))
    _tell(ctx, event, "canceled", _("Subscription ended"), why % {"plan": event.plan_name})


LISTENERS = [started, renewed, payment_failed, canceled]
