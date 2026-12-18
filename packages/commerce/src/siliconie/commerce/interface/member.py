"""Commerce for the people buying (``member``): their cart, checking out, their orders, returns and reviews."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Invalid, Limit, Page, command, page_of, query

from ..application import after, carts, orders
from ..application.ports import store
from . import shapes

MEMBER = ["member"]
BUY = "commerce.buy"
PERMISSIONS = [BUY]
CHECKOUT_LIMIT = (Limit(20, 60, per="actor"),)


@dataclass
class Nothing:
    pass


@dataclass
class ById:
    id: UUID


def _order(o) -> dict[str, Any]:
    s = store()
    return shapes.order(o, s.lines.of(o.id), buyer=True, refunds=s.refunds.of(o.id), returns=s.returns.of_order(o.id))


@dataclass
class Codes:
    codes: dict[str, str] = field(default_factory=dict)  # by place id: a promotion code to try there


@query("commerce.cart.show", permission=BUY, audiences=MEMBER)
def cart_show(ctx: Context, data: Codes) -> dict[str, Any]:
    """Your cart by place, at today's prices less the place's sales, with whether each line can still be had,
    and what promotions and the codes you give take off (a code that cannot be used is said in ``code_error``)."""
    return shapes.cart(carts.show(ctx, data.codes))


@dataclass
class Add:
    variant: UUID | None = None  # an inventory variant; or name any other offer with offer_type and offer
    quantity: str = "1"
    offer_type: str = ""
    offer: UUID | None = None
    slot: str = ""  # for a service booked by the slot: its start, from inventory.public.slots


@command("commerce.cart.add", permission=BUY, audiences=MEMBER)
def cart_add(ctx: Context, data: Add) -> dict[str, Any]:
    """Put something in your cart: an inventory ``variant``, or any ``offer`` of ``offer_type`` (such as
    ``subscriptions.plan``). A service booked by the slot also needs its ``slot``."""
    if data.offer is not None:
        carts.add(ctx, data.offer, data.quantity, data.offer_type or "inventory.variant", data.slot)
    elif data.variant is not None:
        carts.add(ctx, data.variant, data.quantity, slot=data.slot)
    else:
        raise Invalid(fields={"offer": "required"})
    return shapes.cart(carts.show(ctx))


@dataclass
class Change:
    id: UUID
    quantity: str


@command("commerce.cart.change", permission=BUY, audiences=MEMBER)
def cart_change(ctx: Context, data: Change) -> dict[str, Any]:
    carts.change(ctx, data.id, data.quantity)
    return shapes.cart(carts.show(ctx))


@command("commerce.cart.remove", permission=BUY, audiences=MEMBER)
def cart_remove(ctx: Context, data: ById) -> dict[str, Any]:
    carts.remove(ctx, data.id)
    return shapes.cart(carts.show(ctx))


@command("commerce.cart.clear", permission=BUY, audiences=MEMBER)
def cart_clear(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"removed": carts.clear(ctx)}


@dataclass
class Quote:
    place: UUID
    address: dict[str, Any]
    code: str = ""  # the promotion code you will use there


@query("commerce.delivery.quote", permission=BUY, audiences=MEMBER)
def delivery_quote(ctx: Context, data: Quote) -> dict[str, Any]:
    """What delivering your cart's goods from a place to an address costs, and how long it takes."""
    found = orders.quote(ctx, data.place, data.address, data.code)
    return {**found, "fee": shapes.money(found["fee"])}


@dataclass
class Checkout:
    key: str  # make one per checkout; sending it again answers the same orders
    deliveries: dict[str, Any] = field(default_factory=dict)  # by place id: {"method", "address", "phone"}
    note: str = ""
    codes: dict[str, str] = field(default_factory=dict)  # by place id: a promotion code to use there


@command("commerce.checkout", permission=BUY, audiences=MEMBER, limits=CHECKOUT_LIMIT)
def checkout(ctx: Context, data: Checkout) -> dict[str, Any]:
    """Place your cart: one order per place, holding the stock while you pay each order's invoice (its link is
    ``invoice_token``). Free orders are paid at once. Promotions are taken off, with the code given for a place."""
    placed = orders.checkout(ctx, data.key, data.deliveries, data.note, data.codes)
    return {"orders": [_order(o) for o in placed]}


@query("commerce.order.mine", permission=BUY, audiences=MEMBER)
def order_mine(ctx: Context, data: Page) -> dict[str, Any]:
    return page_of(ctx, lambda after_, limit: store().orders.of_buyer(ctx.actor.id, after_, limit), data,
                   shapes.brief)


@query("commerce.order.show", permission=BUY, audiences=MEMBER)
def order_show(ctx: Context, data: ById) -> dict[str, Any]:
    """One of your orders, with its pickup code."""
    return _order(orders.find(data.id, buyer=ctx.actor.id))


@dataclass
class Cancel:
    id: UUID
    reason: str = ""


@command("commerce.order.cancel", permission=BUY, audiences=MEMBER)
def order_cancel(ctx: Context, data: Cancel) -> dict[str, Any]:
    """Call off an order you have not paid yet."""
    return _order(orders.cancel(ctx, orders.find(data.id, buyer=ctx.actor.id), data.reason, by_buyer=True))


@dataclass
class AskReturn:
    line: UUID
    quantity: str
    reason: str


@command("commerce.return.ask", permission=BUY, audiences=MEMBER)
def return_ask(ctx: Context, data: AskReturn) -> dict[str, Any]:
    """Ask to send back something you received, within the place's days."""
    return shapes.ret(after.ask_return(ctx, data.line, data.quantity, data.reason))


@dataclass
class Review:
    line: UUID
    rating: int
    comment: str = ""


@command("commerce.review.post", permission=BUY, audiences=MEMBER)
def review_post(ctx: Context, data: Review) -> dict[str, Any]:
    """Review something you received, once: 1 to 5, and words if you like."""
    return shapes.review(after.review(ctx, data.line, data.rating, data.comment))


OPERATIONS = [cart_show, cart_add, cart_change, cart_remove, cart_clear, delivery_quote, checkout, order_mine,
              order_show, order_cancel, return_ask, review_post]
