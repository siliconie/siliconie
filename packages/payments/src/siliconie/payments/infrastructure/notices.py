"""Telling a place's owners about its money, through notifications (when installed): money that came in (on the
phone only: there can be many), and payouts that went out or failed and refunds (on the phone and by email).
A place turns the money-in notices off with ``payments.tell_owners``. Owners come from authority."""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on, registry
from siliconie.kernel.settings import resolve
from siliconie.notifications.interface import api as notifications

from ..application.ports import store

IMPORTANT = ("push", "email")
# Payments a business takes through its own systems: those systems are told by webhook, and there can be many.
QUIET = ("gateway.", "legacy.")


def _owners(container: Any) -> list:
    try:
        from siliconie.authority.interface import api as authority
    except ImportError:
        return []
    return authority.owners(container)


def _sum(value: Any, currency: str) -> str:
    amount = abs(Decimal(str(value)))
    return f"{currency} {amount:,.0f}" if amount == amount.to_integral() else f"{currency} {amount:,.2f}"


@on("payments.payment.succeeded")
def succeeded(ctx: Context, event: Any) -> None:
    if getattr(event, "test", False):
        return  # no money moved
    people = _owners(event.container)
    if not people:
        return
    p = store().payments.get(event.payment)
    number = p.account if p is not None else ""
    if event.kind == "charge":
        place = registry.one("kernel.container_directory").resolve(event.container)
        if event.purpose.startswith(QUIET) or place is None or not resolve("payments.tell_owners", place):
            return
        notifications.notify(ctx, people, "payments.received",
                             _("You received %(amount)s") % {"amount": _sum(event.amount, event.currency)},
                             body=_("From %(number)s") % {"number": number} if number else "",
                             link=f"/payments/{event.payment}", container=event.container)
    elif event.kind == "payout":
        notifications.notify(ctx, people, "payments.paid_out",
                             _("%(amount)s was sent to %(number)s")
                             % {"amount": _sum(event.amount, event.currency), "number": number or _("the payee")},
                             link=f"/payments/{event.payment}", container=event.container, channels=IMPORTANT)
    elif event.kind == "refund":
        notifications.notify(ctx, people, "payments.refunded",
                             _("%(amount)s was given back to %(number)s")
                             % {"amount": _sum(event.amount, event.currency), "number": number or _("the payer")},
                             link=f"/payments/{event.payment}", container=event.container, channels=IMPORTANT)


@on("payments.payment.failed")
def failed(ctx: Context, event: Any) -> None:
    if event.kind == "charge":
        return  # the payer said no, or their number could not pay: nothing for the owners to do
    people = _owners(event.container)
    if people:
        p = store().payments.get(event.payment)
        notifications.notify(ctx, people, f"payments.{event.kind}_failed",
                             _("A %(kind)s of %(amount)s did not go through") % {
                                 "kind": _("payout") if event.kind == "payout" else _("refund"),
                                 "amount": _sum(event.amount, event.currency)},
                             body=(p.detail if p is not None else "") or "",
                             link=f"/payments/{event.payment}", container=event.container, channels=IMPORTANT)


PLUGINS: list[Any] = []
LISTENERS = [succeeded, failed]
