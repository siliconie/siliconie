"""Where notifications is installed: thanking givers with an account, and telling them of a pledge kept and a
statement issued."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications


def _tell(event: Any, person: Any, kind: str, title: str, link: str) -> None:
    if person is None:
        return
    with system_context(event.container) as there:
        notifications.notify(there, [person], kind, title, link=link, container=event.container)


@on("giving.gift.recorded")
def recorded(ctx: Context, event: Any) -> None:
    _tell(event, event.person, "giving.gift.recorded",
          _("Thank you for %(currency)s %(amount)s to %(fund)s (receipt %(receipt)s)") % {
              "currency": event.currency, "amount": event.amount, "fund": event.fund_name,
              "receipt": event.receipt}, "/giving")


@on("giving.pledge.fulfilled")
def fulfilled(ctx: Context, event: Any) -> None:
    _tell(event, event.person, "giving.pledge.fulfilled",
          _("You kept your pledge of %(total)s to %(fund)s. Thank you!") % {"total": event.total,
                                                                          "fund": event.fund_name}, "/giving")


@on("giving.statement.issued")
def issued(ctx: Context, event: Any) -> None:
    _tell(event, event.person, "giving.statement.issued",
          _("Your giving statement for %(year)s is ready") % {"year": event.year},
          f"/giving/statements/{event.statement}")


PLUGINS: list[Any] = []
LISTENERS = [recorded, fulfilled, issued]
