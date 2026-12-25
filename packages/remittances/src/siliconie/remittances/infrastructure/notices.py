"""Where notifications is installed: telling whoever prepared a remittance that it was confirmed or disputed."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications


def _tell(event: Any, kind: str, title: str) -> None:
    if event.preparer is None:
        return
    with system_context(event.container) as there:
        notifications.notify(there, [event.preparer], kind, title, link=f"/remittances/{event.remittance}",
                             container=event.container)


@on("remittances.remittance.confirmed")
def confirmed(ctx: Context, event: Any) -> None:
    _tell(event, "remittances.confirmed", _("Your remittance for %(month)s was confirmed: %(amount)s received")
          % {"month": event.month, "amount": event.received_amount})


@on("remittances.remittance.disputed")
def disputed(ctx: Context, event: Any) -> None:
    _tell(event, "remittances.disputed", _("Your remittance for %(month)s was disputed: %(reason)s")
          % {"month": event.month, "reason": event.reason})


PLUGINS: list[Any] = []
LISTENERS = [confirmed, disputed]
