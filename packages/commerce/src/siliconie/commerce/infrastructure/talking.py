"""An order as a thread's subject, where thread is installed: the buyer and the place's staff talk about it there.
Once someone has started the conversation, each step of the order (paid, ready, sent, cancelled, a return and its
answer, a refund) is posted in it as a note; the place's answer to a return opens it if need be."""
from __future__ import annotations

import dataclasses
from typing import Any
from uuid import UUID

from django.utils.translation import gettext as _

from siliconie.kernel import Context, allowed, on, plugin, registry
from siliconie.thread.interface import api as threads
from siliconie.thread.interface.subjects import Subject

from ..application.ports import store
from ..domain import entities as e

SELL = "commerce.sell"


def _order(subject_id: Any) -> e.Order | None:
    try:
        return store().orders.get(UUID(str(subject_id)))
    except ValueError:
        return None


def _staff(ctx: Any, o: e.Order) -> bool:
    if ctx.actor.system:
        return True
    there = registry.one("kernel.container_directory").resolve(o.container_id)
    return there is not None and allowed(dataclasses.replace(ctx, container=there), SELL)


@plugin("commerce_thread", default=True)
class Orders(Subject):
    type = e.ORDER

    def place(self, ctx: Any, subject_id: str) -> UUID | None:
        found = _order(subject_id)
        return found.container_id if found else None

    def can_take_part(self, ctx: Any, subject_id: str) -> bool:
        o = _order(subject_id)
        return o is not None and (ctx.actor.id == o.buyer or _staff(ctx, o))

    def can_moderate(self, ctx: Any, subject_id: str) -> bool:
        o = _order(subject_id)
        return o is not None and _staff(ctx, o)

    def people(self, ctx: Any, subject_id: str) -> list[UUID]:
        o = _order(subject_id)
        return [o.buyer] if o else []

    def title(self, ctx: Any, subject_id: str) -> str:
        o = _order(subject_id)
        return _("Order %(number)s") % {"number": o.number} if o else ""

    def link(self, ctx: Any, subject_id: str) -> str:
        return f"/orders/{subject_id}"


def _step(ctx: Context, order: UUID, code: str, text: str, *, open_it: bool = False) -> None:
    if open_it or threads.of_subject(e.ORDER, order) is not None:
        threads.note(ctx, e.ORDER, order, code, text)


@on("commerce.order.paid")
def paid(ctx: Context, event: Any) -> None:
    _step(ctx, event.order, "paid", _("Paid."))


@on("commerce.order.fulfilled")
def fulfilled(ctx: Context, event: Any) -> None:
    _step(ctx, event.order, "fulfilled", _("Everything on the order is done."))


@on("commerce.order.cancelled")
def cancelled(ctx: Context, event: Any) -> None:
    text = _("Cancelled.") if not event.reason else _("Cancelled: %(reason)s") % {"reason": event.reason}
    _step(ctx, event.order, "cancelled", text)


@on("commerce.line.changed")
def line_changed(ctx: Context, event: Any) -> None:
    states = {e.IN_PROGRESS: _("is under way"), e.READY: _("is ready"), e.COMPLETED: _("is done"),
              e.FAILED: _("couldn't be done"), e.CANCELLED: _("was cancelled"), e.PENDING: _("is waiting")}
    _step(ctx, event.order, f"line_{event.status}",
          f"{event.title} {states.get(event.status, event.status)}.")


@on("commerce.return.requested")
def return_requested(ctx: Context, event: Any) -> None:
    _step(ctx, event.order, "return_requested", _("A return was asked for."))


@on("commerce.return.decided")
def return_decided(ctx: Context, event: Any) -> None:
    text = {"approved": _("The return was approved."), "rejected": _("The return was refused."),
            "received": _("The returned goods were received."),
            "refunded": _("The return was refunded.")}.get(event.status, event.status)
    if event.note:
        text = f"{text} {event.note}"
    _step(ctx, event.order, f"return_{event.status}", text, open_it=bool(event.note))


@on("commerce.refund.recorded")
def refund_recorded(ctx: Context, event: Any) -> None:
    _step(ctx, event.order, "refunded",
          _("Refunded %(amount)s %(currency)s.") % {"amount": event.amount, "currency": event.currency})


PLUGINS = [Orders]
LISTENERS = [paid, fulfilled, cancelled, line_changed, return_requested, return_decided, refund_recorded]
