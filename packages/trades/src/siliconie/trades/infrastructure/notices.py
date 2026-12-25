"""Where notifications is installed: telling the buyer and whoever set the trade up how it moves."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext_lazy as lazy

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications

TO_BUYER = {
    "agreed": lazy("%(reference)s: %(title)s is ready for your order"),
    "confirmed": lazy("%(reference)s: %(title)s is confirmed; its invoices are ready"),
    "inspected": lazy("%(reference)s: %(title)s was inspected"),
    "dispatched": lazy("%(reference)s: %(title)s is on its way"),
    "cancelled": lazy("%(reference)s: %(title)s was cancelled"),
}
TO_SELLER = {
    "ordered": lazy("%(reference)s: %(title)s was ordered"),
    "delivered": lazy("%(reference)s: %(title)s was received"),
    "settled": lazy("%(reference)s: %(title)s is delivered and paid"),
    "disputed": lazy("%(reference)s: %(title)s is disputed"),
}


@on("trades.trade.moved")
def moved(ctx: Context, event: Any) -> None:
    words = {"reference": event.reference, "title": event.title}
    with system_context(event.container) as there:
        if event.stage in TO_BUYER:
            notifications.notify(there, [event.person], f"trades.trade.{event.stage}",
                                 str(TO_BUYER[event.stage]) % words, body=event.note or "",
                                 link=f"/trades/{event.trade}", container=event.container)
        if event.stage in TO_SELLER and event.made_by is not None:
            notifications.notify(there, [event.made_by], f"trades.trade.{event.stage}",
                                 str(TO_SELLER[event.stage]) % words, body=event.note or "",
                                 link=f"/trades/{event.trade}", container=event.container)



@on("trades.trade.recalled")
def recalled(ctx: Context, event: Any) -> None:
    title = str(lazy("%(reference)s: the goods were recalled")) % {"reference": event.reference}
    body = str(lazy("Lot %(code)s was recalled: %(reason)s")) % {"code": event.code, "reason": event.reason}
    with system_context(event.container) as there:
        notifications.notify(there, list({event.person, *([event.made_by] if event.made_by else [])}),
                             "trades.trade.recalled", title, body=body, link=f"/trades/{event.trade}",
                             container=event.container)


PLUGINS: list[Any] = []
LISTENERS = [moved, recalled]
