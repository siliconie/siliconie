"""Telling a person through notifications when a top-up came or failed, when money came back to their wallet, when
someone sent them money, and what became of a withdrawal.
Types start with ``wallet.``, so people can mute them."""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from siliconie.identity.interface import api as identity
from siliconie.kernel import Context, on
from siliconie.notifications.interface import api as notifications

from ..domain import entities as e


def _sum(value: Any, currency: str) -> str:
    return f"{abs(Decimal(value)):,.2f} {currency}"


@on("wallet.top_up.settled")
def top_up_settled(ctx: Context, event: Any) -> None:
    if event.status == e.DONE:
        title = _("%(amount)s is in your wallet") % {"amount": _sum(event.credited, event.currency)}
    elif event.status == e.FAILED:
        title = _("Your wallet top-up of %(amount)s did not go through") % {
            "amount": _sum(event.amount, event.currency)}
    else:
        title = _("Your top-up came but is not in your wallet yet; support will put it right")
    notifications.notify(ctx, [event.person], f"wallet.top_up_{event.status}", title)


@on("wallet.withdrawal.settled")
def withdrawal_settled(ctx: Context, event: Any) -> None:
    if event.status == e.DONE:
        title = _("%(amount)s was sent to your phone") % {"amount": _sum(event.received, event.currency)}
    else:
        title = _("Your withdrawal of %(amount)s did not go through; the money is back in your wallet") % {
            "amount": _sum(event.amount, event.currency)}
    notifications.notify(ctx, [event.person], f"wallet.withdrawal_{event.status}", title)


@on("wallet.moved")
def moved(ctx: Context, event: Any) -> None:
    if event.kind == e.RECEIVED and event.other_person is not None:
        sender = identity.actor(event.other_person)
        title = _("%(name)s sent you %(amount)s") % {"name": (sender.display_name if sender else "") or _("Someone"),
                                                    "amount": _sum(event.amount, event.currency)}
        body = "\n".join(part for part in (event.note, _("Your wallet now has %(balance)s.") % {
            "balance": _sum(event.balance, event.currency)}) if part)
        notifications.notify(ctx, [event.person], "wallet.received", title, body=body)
    if event.kind == e.REFUND:
        notifications.notify(ctx, [event.person], "wallet.refund",
                             _("%(amount)s came back to your wallet") % {"amount": _sum(event.amount, event.currency)},
                             body=_("Your wallet now has %(balance)s.") % {"balance": _sum(event.balance,
                                                                                           event.currency)})


LISTENERS = [top_up_settled, withdrawal_settled, moved]
