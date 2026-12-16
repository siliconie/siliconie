"""Commerce for a place's staff (``manage``): its orders and their lines, returns, refunds and replies to reviews."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import after, orders
from ..application.ports import store
from . import shapes

MANAGE = ["manage"]
SELL = "commerce.sell"
PERMISSIONS = [SELL]


@dataclass
class ById:
    id: UUID


def _order(o) -> dict[str, Any]:
    s = store()
    return {**shapes.order(o, s.lines.of(o.id), buyer=False, refunds=s.refunds.of(o.id),
                           returns=s.returns.of_order(o.id)),
            "refundable_online": shapes.money(after.refundable_online(o))}


@dataclass
class OrderFilter(Page):
    status: str = ""


@query("commerce.order.list", permission=SELL, audiences=MANAGE)
def order_list(ctx: Context, data: OrderFilter) -> dict[str, Any]:
    """The place's orders, by status (placed, paid, fulfilled, cancelled)."""
    return page_of(ctx, lambda after_, limit: store().orders.of_place(ctx.container.id, after_, limit,
                                                                      status=data.status), data, shapes.brief)


@query("commerce.order.get", permission=SELL, audiences=MANAGE)
def order_get(ctx: Context, data: ById) -> dict[str, Any]:
    return _order(orders.find(data.id, place=ctx.container.id))


@dataclass
class Cancel:
    id: UUID
    reason: str


@command("commerce.order.call_off", permission=SELL, audiences=MANAGE)
def order_call_off(ctx: Context, data: Cancel) -> dict[str, Any]:
    """Cancel an order before anything was handed over. A paid one's stock goes back, and what was paid is owed
    back: record the refund once it is given."""
    return _order(orders.cancel(ctx, orders.find(data.id, place=ctx.container.id), data.reason, by_buyer=False))


@dataclass
class Step:
    id: UUID
    action: str  # start, ready, complete, fail or retry
    scheduled_at: str = ""  # for a service being booked
    pickup_code: str = ""  # the buyer's, when they collect
    reason: str = ""  # why it failed


@command("commerce.line.step", permission=SELL, audiences=MANAGE)
def line_step(ctx: Context, data: Step) -> dict[str, Any]:
    """Move a paid line on: book a service (start), say goods are ready to collect (ready), hand them over with the
    buyer's pickup code or finish a service (complete), say it failed (fail), or try a failed one again (retry)."""
    return shapes.line(orders.step(ctx, data.id, data.action, scheduled_at=data.scheduled_at,
                                   pickup_code=data.pickup_code, reason=data.reason))


@dataclass
class RecordRefund:
    order: UUID
    amount: str
    method: str = ""  # such as mobile money, bank or cash
    reference: str = ""


@dataclass
class SendRefund:
    order: UUID
    amount: str = ""  # empty: what is owed back, else all that may go back online


@command("commerce.refund.send", permission=SELL, audiences=MANAGE)
def refund_send(ctx: Context, data: SendRefund) -> dict[str, Any]:
    """Send money back to the buyer through the payments that paid the order online. Each refund shows as sent
    until the provider answers; the order counts it once it went through."""
    order = orders.find(data.order, place=ctx.container.id)
    after.send_refund(ctx, order, data.amount)
    return _order(orders.find(data.order))


@command("commerce.refund.record", permission=SELL, audiences=MANAGE)
def refund_record(ctx: Context, data: RecordRefund) -> dict[str, Any]:
    """Record money the place gave back to the buyer."""
    order = orders.find(data.order, place=ctx.container.id)
    after.record_refund(ctx, order, data.amount, data.method, data.reference)
    return _order(orders.find(data.order))


@dataclass
class ReturnFilter(Page):
    status: str = ""


@query("commerce.return.list", permission=SELL, audiences=MANAGE)
def return_list(ctx: Context, data: ReturnFilter) -> dict[str, Any]:
    return page_of(ctx, lambda after_, limit: store().returns.of_place(ctx.container.id, after_, limit,
                                                                       status=data.status), data, _ret)


def _ret(r) -> dict[str, Any]:
    """A return; one received back also says how its refund may go (see ``after.return_refund_state``)."""
    return {**shapes.ret(r), **(after.return_refund_state(r) if r.status == "received" else {})}


@dataclass
class Decide:
    id: UUID
    approve: bool
    note: str = ""
    amount: str = ""  # to refund; the line's price by default


@command("commerce.return.decide", permission=SELL, audiences=MANAGE)
def return_decide(ctx: Context, data: Decide) -> dict[str, Any]:
    """Approve a return (with what will be refunded) or refuse it, saying why."""
    found = after.find_return(data.id, ctx.container.id)
    return shapes.ret(after.decide_return(ctx, found, data.approve, data.note, data.amount))


@command("commerce.return.receive", permission=SELL, audiences=MANAGE)
def return_receive(ctx: Context, data: ById) -> dict[str, Any]:
    """The returned goods came back: they go back on the shelf (digital goods are taken back)."""
    return shapes.ret(after.receive_return(ctx, after.find_return(data.id, ctx.container.id)))


@dataclass
class RefundReturn:
    id: UUID
    method: str = ""
    reference: str = ""
    online: bool = False  # send it back through the payments that paid the order, instead of saying it was paid


@command("commerce.return.refund", permission=SELL, audiences=MANAGE)
def return_refund(ctx: Context, data: RefundReturn) -> dict[str, Any]:
    """Say the approved amount was paid back, or send it back online (``online``)."""
    found = after.find_return(data.id, ctx.container.id)
    return _ret(after.refund_return(ctx, found, data.method, data.reference, online=data.online))


@dataclass
class Reply:
    id: UUID
    text: str


@command("commerce.review.reply", permission=SELL, audiences=MANAGE)
def review_reply(ctx: Context, data: Reply) -> dict[str, Any]:
    """Answer a review of one of the place's items, once."""
    return shapes.review(after.reply(ctx, data.id, data.text))


OPERATIONS = [order_list, order_get, order_call_off, line_step, refund_send, refund_record, return_list, return_decide,
              return_receive, return_refund, review_reply]
