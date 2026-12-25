"""Where notifications is installed: telling the buyer about quotes sent to them, and whoever wrote a quote how it
was answered."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext_lazy as lazy

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications

TO_BUYER = {
    "sent": lazy("A quote for %(title)s (%(number)s)"),
    "paid": lazy("%(title)s is paid in full (%(number)s)"),
    "withdrawn": lazy("The quote for %(title)s was withdrawn (%(number)s)"),
    "cancelled": lazy("%(title)s was cancelled (%(number)s)"),
}
TO_SELLER = {
    "accepted": lazy("%(number)s for %(title)s was accepted"),
    "declined": lazy("%(number)s for %(title)s was declined"),
    "expired": lazy("%(number)s for %(title)s ran out unanswered"),
    "paid": lazy("%(number)s for %(title)s is paid in full"),
}


@on("quotes.quote.changed")
def changed(ctx: Context, event: Any) -> None:
    words = {"title": event.title, "number": event.number}
    with system_context(event.container) as there:
        if event.status in TO_BUYER:
            notifications.notify(there, [event.person], f"quotes.quote.{event.status}",
                                 str(TO_BUYER[event.status]) % words, body=event.note or "",
                                 link=f"/quotes/{event.quote}", container=event.container)
        if event.status in TO_SELLER and event.made_by is not None:
            notifications.notify(there, [event.made_by], f"quotes.quote.{event.status}",
                                 str(TO_SELLER[event.status]) % words, body=event.note or "",
                                 link=f"/quotes/{event.quote}", container=event.container)


PLUGINS: list[Any] = []
LISTENERS = [changed]
