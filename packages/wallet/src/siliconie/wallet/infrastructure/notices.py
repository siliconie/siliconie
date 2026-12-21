"""Telling a person through notifications when a top-up came or failed, and when money came back to their wallet.
Types start with ``wallet.``, so people can mute them."""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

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


@on("wallet.moved")
def moved(ctx: Context, event: Any) -> None:
    if event.kind == e.REFUND:
        notifications.notify(ctx, [event.person], "wallet.refund",
                             _("%(amount)s came back to your wallet") % {"amount": _sum(event.amount, event.currency)},
                             body=_("Your wallet now has %(balance)s.") % {"balance": _sum(event.balance,
                                                                                           event.currency)})


LISTENERS = [top_up_settled, moved]
