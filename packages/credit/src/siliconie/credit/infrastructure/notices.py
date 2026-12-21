"""Telling people through notifications: the customer, when what they owe changes; the place's managers, when a limit
is nearly used. Types start with ``credit.``, so people can mute them."""
from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from siliconie.container.interface import api as containers
from siliconie.kernel import ActorRef, Context, allowed, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications

from ..application.ports import store
from ..domain import entities as e

LIMITS = "credit.limits"


def _sum(value: Any, currency: str) -> str:
    return f"{abs(Decimal(value)):,.2f} {currency}"


@on("credit.movement.made")
def movement_made(ctx: Context, event: Any) -> None:
    c = store().customers.get(event.customer)
    if c is None or c.person_id is None or c.person_id == event.by:
        return
    place = containers.names([event.container]).get(event.container, "")
    what = {"place": place, "amount": _sum(event.delta, event.currency)}
    if event.kind == e.CHARGE:
        title = _("%(amount)s on credit at %(place)s") % what
    elif event.kind == e.PAYMENT:
        title = _("%(place)s received %(amount)s from you") % what
    elif event.kind == e.REFUND:
        title = _("%(place)s sent %(amount)s back to you") % what
    else:
        title = _("%(place)s changed what you owe") % what
    owed = Decimal(event.balance)
    left = {"balance": _sum(owed, event.currency)}
    body = (_("You now owe %(balance)s.") if owed >= 0 else _("You now have %(balance)s there in advance.")) % left
    notifications.notify(ctx, [c.person_id], f"credit.{event.kind}", title, body=body, container=event.container)


@on("credit.limit.near")
def limit_near(ctx: Context, event: Any) -> None:
    c = store().customers.get(event.customer)
    if c is None:
        return
    with system_context(event.container) as there:
        managers = [p for p in containers.member_ids(event.container) if p != event.by
                    and allowed(replace(there, actor=ActorRef(p, "person", assurance=2)), LIMITS)]
        title = _("%(name)s has used all their credit") if event.reached else _("%(name)s has nearly used their credit")
        if managers:
            notifications.notify(there, managers, "credit.limit", title % {"name": c.name},
                                 body=_("They owe %(balance)s of a limit of %(limit)s.") % {
                                     "balance": _sum(event.balance, event.currency),
                                     "limit": _sum(event.limit, event.currency)}, container=event.container)


@on("credit.repayment.settled")
def repayment_settled(ctx: Context, event: Any) -> None:
    if event.status == e.FAILED and event.asked_by is not None:
        notifications.notify(ctx, [event.asked_by], "credit.repayment_failed", _("A credit payment did not go through"),
                             body=_("%(amount)s was not paid. Nothing changed.") % {
                                 "amount": _sum(event.amount, event.currency)}, container=event.container)


LISTENERS = [movement_made, limit_near, repayment_settled]
