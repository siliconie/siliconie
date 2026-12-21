"""Telling a place's managers through notifications when a sale is voided, other than whoever voided it. Types start
with ``pos.``, so people can mute them."""
from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from siliconie.container.interface import api as containers
from siliconie.kernel import ActorRef, Context, allowed, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications

VOID = "pos.void"


@on("pos.sale.voided")
def voided(ctx: Context, event: Any) -> None:
    with system_context(event.container) as there:
        managers = [p for p in containers.member_ids(event.container) if p != event.by
                    and allowed(replace(there, actor=ActorRef(p, "person", assurance=2)), VOID)]
        if not managers:
            return
        what = {"number": event.number, "total": f"{Decimal(event.total):,.2f} {event.currency}"}
        notifications.notify(there, managers, "pos.sale_voided", _("Receipt %(number)s voided") % what,
                             body=_("%(total)s: %(reason)s") % {**what, "reason": event.reason},
                             container=event.container)


LISTENERS = [voided]
