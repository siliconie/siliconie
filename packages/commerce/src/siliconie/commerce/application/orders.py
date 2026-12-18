"""Orders: a checkout turns the cart into one order per place, at today's prices, holding the stock while the
buyer pays through a billing invoice (a free order is paid at once). Once paid, each line is fulfilled: digital
goods are handed over, services are scheduled and done, goods are collected with the pickup code or delivered
(through the ``Shipping`` plug-in). An order nobody paid in time is cancelled and its stock let go."""
from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from siliconie.kernel import Conflict, Context, Forbidden, Invalid, NotFound, jobs
from siliconie.kernel.isolation import system_context

from siliconie.billing.interface import api as billing
from siliconie.geo.interface import api as geo

from ..domain import entities as e
from ..domain import rules
from . import events as ev
from . import pricing
from .carts import check_quantity, described, for_sale
from .ports import as_uuid, now, offer, refusals, require_entitled, shipping, store

EXPIRE = "commerce.order.expire"


def reference(order: e.Order) -> str:
    """What the order's offers are held and sold under (such as stock, in inventory)."""
    return f"{e.ORDER}:{order.id}"


def line_reference(line: e.OrderLine) -> str:
    return f"commerce.line:{line.id}"


def find(order_id: Any, *, place: UUID | None = None, buyer: UUID | None = None) -> e.Order:
    try:
        found = store().orders.get(as_uuid(order_id))
    except ValueError:
        found = None
    if found is None or (place is not None and found.container_id != place) or (
            buyer is not None and found.buyer != buyer):
        raise NotFound(code="order_not_found")
    return found


def find_line(line_id: Any, place: UUID) -> tuple[e.Order, e.OrderLine]:
    try:
        line = store().lines.get(as_uuid(line_id))
    except ValueError:
        line = None
    if line is None or line.container_id != place:
        raise NotFound(code="line_not_found")
    return find(line.order_id), line


def _emit_line(ctx: Context, order: e.Order, line: e.OrderLine, previous: str) -> None:
    if line.status != previous:
        ctx.emit(ev.LineChanged(line=line.id, order=order.id, container=order.container_id, buyer=order.buyer,
                                title=line.title, status=line.status, previous=previous))


# Checking out.

def checkout(ctx: Context, key: str, deliveries: dict[str, Any] | None = None, note: str = "",
             codes: dict[str, Any] | None = None) -> list[e.Order]:
    """Place the person's cart: one order per place, all or none. ``deliveries`` says, by place id, how its goods
    reach the buyer: ``{"method": "pickup"}`` or ``{"method": "delivery", "address": {...}, "phone": "..."}``.
    ``codes`` gives, by place id, a promotion code to use there.
    Placing the same ``key`` again answers the orders it already made."""
    with refusals():
        key = rules.text(key, "checkout", 64, required=True)
        note = rules.text(note, "note", 500)
    s = store()
    done = s.orders.of_checkout(ctx.actor.id, key)
    if done:
        return done
    cart = s.carts.of(ctx.actor.id)
    if not cart:
        raise Conflict(code="cart_empty")
    groups: dict[UUID, list[e.CartLine]] = {}
    for line in cart:
        groups.setdefault(line.container_id, []).append(line)
    deliveries = deliveries or {}
    codes = codes or {}
    if not isinstance(deliveries, dict):
        raise Invalid(fields={"deliveries": "invalid"})
    if not isinstance(codes, dict):
        raise Invalid(fields={"codes": "invalid"})
    placed = [_place(ctx, place, lines, key, deliveries.get(str(place)) or {}, note,
                     str(codes.get(str(place)) or "")) for place, lines in groups.items()]
    s.carts.delete([x.id for x in cart])
    return placed


def _place(ctx: Context, place: UUID, cart: list[e.CartLine], key: str, choice: dict[str, Any],
           note: str, code: str = "") -> e.Order:
    from siliconie.identity.interface import api as identity

    s = store()
    with system_context(place) as there:
        require_entitled(there)
        at = now()
        order = e.Order(id=uuid4(), number=f"ORD-{rules.code(8)}", container_id=place, buyer=ctx.actor.id,
                        checkout=key, note=note, placed_at=at, updated_at=at)
        person = identity.actor(ctx.actor.id)
        order.buyer_name = person.display_name if person else ""
        lines: list[e.OrderLine] = []
        infos: list[dict[str, Any]] = []
        weight = 0
        currencies = set()
        for i, c in enumerate(cart):
            info = for_sale(c.offer_type, c.offer_id)
            why = offer(c.offer_type).refuse(order.buyer, info)
            if why:
                raise Conflict(code=why)
            check_quantity(info, c.quantity)
            currencies.add(info["currency"])
            infos.append(info)
            price = Decimal(info["price"])
            kind = rules.fulfilment(info["kind"])
            if kind == e.PHYSICAL:
                weight += int(Decimal(info["weight_grams"] or 0) * c.quantity)
            lines.append(e.OrderLine(id=uuid4(), order_id=order.id, container_id=place, offer_id=c.offer_id,
                                     offer_type=c.offer_type, item_id=info["item"], title=info["title"],
                                     kind=info["kind"], fulfilment=kind, quantity=c.quantity, unit_price=price,
                                     total=rules.money(price * c.quantity), options=dict(info["options"] or {}),
                                     position=i, detail={"scheduled_at": c.slot.isoformat()} if c.slot else {}))
        if len(currencies) > 1:
            raise Conflict(code="mixed_currencies")
        order.currency = currencies.pop()
        found = pricing.priced(place, order.buyer, order.currency,
                               [pricing.line_of(i, x.offer_type, x.offer_id, infos[i], x.quantity, x.unit_price)
                                for i, x in enumerate(lines)], code)
        for i, x in enumerate(lines):
            sale = (found["lines"] or {}).get(str(i)) or {}
            if sale.get("unit_price") is not None and Decimal(str(sale["unit_price"])) < x.unit_price:
                x.detail["list_price"] = str(x.unit_price)
                x.detail["promotion"] = sale.get("label") or ""
                x.unit_price = rules.money(Decimal(str(sale["unit_price"])))
                x.total = rules.money(x.unit_price * x.quantity)
            if sale.get("discount"):
                x.detail["discount"] = str(rules.money(Decimal(str(sale["discount"]))))
        order.subtotal = sum((x.total for x in lines), e.ZERO)
        order.discount = min(rules.money(found["discount"]), order.subtotal)
        order.discount_note = str(found.get("note") or "")[:300]
        _how(there, order, choice, any(x.fulfilment == e.PHYSICAL for x in lines), weight,
             free=bool(found.get("free_delivery")), value=order.subtotal - order.discount)
        order.total = order.subtotal - order.discount + order.shipping_fee
        order.expires_at = at + timedelta(minutes=int(there.settings("commerce.hold_minutes") or 30))
        s.orders.add(order)
        for x in lines:
            s.lines.add(x)
        minutes = int(there.settings("commerce.hold_minutes") or 30)
        for offer_type, these in _by_type(lines).items():
            offer(offer_type).reserve(there, these, reference(order), minutes)
        pricing.redeem(there, reference(order), order.buyer, found)
        there.emit(ev.OrderPlaced(order=order.id, container=place, buyer=order.buyer, number=order.number,
                                  total=str(order.total), currency=order.currency))
        if order.total == 0:
            pay(there, order.id)
            return store().orders.get(order.id)
        bill = [{"description": _described(x), "quantity": str(x.quantity), "unit_price": str(x.unit_price)}
                for x in lines]
        if order.shipping_fee:
            bill.append({"description": "Delivery", "quantity": "1", "unit_price": str(order.shipping_fee)})
        made = billing.bill(there, {"customer": order.buyer, "currency": order.currency, "lines": bill,
                                    "notes": f"Order {order.number}", "source_type": e.ORDER,
                                    "source_id": str(order.id), "discount": str(order.discount),
                                    "discount_note": order.discount_note})
        order.invoice_id, order.invoice_token = made["id"], made["token"]
        s.orders.save(order)
        jobs.schedule(EXPIRE, {"id": str(order.id)}, container=place, at=order.expires_at,
                      key=f"{EXPIRE}:{order.id}")
        return order


def _by_type(lines: list[e.OrderLine]) -> dict[str, list[dict[str, Any]]]:
    """The lines by offer type, as the offer hooks take them."""
    out: dict[str, list[dict[str, Any]]] = {}
    for x in lines:
        out.setdefault(x.offer_type, []).append({"offer": x.offer_id, "quantity": x.quantity,
                                                 "slot": (x.detail or {}).get("scheduled_at")})
    return out


def _weight(line: e.OrderLine) -> int:
    """Grams, from what the offer says each weighs."""
    found = described(line.offer_type, line.offer_id) or {}
    return int(Decimal(str(found.get("weight_grams") or 0)) * line.quantity)


def _described(x: e.OrderLine) -> str:
    extra = ", ".join(f"{k} {v}" for k, v in x.options.items())
    return f"{x.title} ({extra})"[:300] if extra else x.title[:300]


def _how(there: Context, order: e.Order, choice: dict[str, Any], physical: bool, weight: int, *,
         free: bool = False, value: Decimal | None = None) -> None:
    """How the order reaches the buyer, and what delivery costs."""
    if not physical:
        order.method = e.NONE
        return
    order.pickup_code = rules.pickup_code()
    method = choice.get("method") or e.PICKUP
    if method not in (e.PICKUP, e.DELIVERY):
        raise Invalid(fields={"method": "invalid"})
    if method == e.PICKUP:
        if not there.settings("commerce.pickup"):
            raise Conflict(code="no_pickup_here")
        order.method = e.PICKUP
        return
    ship = shipping()
    if ship is None or not there.settings("commerce.delivery"):
        raise Conflict(code="no_delivery_here")
    with refusals():
        order.address = geo.address(choice.get("address"))
        order.phone = rules.text(choice.get("phone"), "phone", 30, required=True)
    worth = order.subtotal if value is None else value
    quote = ship.quote(order.container_id, order.address, weight, worth, order.currency or "")
    if quote is None:
        raise Conflict(code="no_delivery_here")
    order.method = e.DELIVERY
    order.shipping_fee = e.ZERO if free else rules.money(Decimal(str(quote["fee"])))
    order.eta_days = quote.get("eta_days")


def quote(ctx: Context, place: Any, address: Any, code: str = "") -> dict[str, Any]:
    """What delivering the person's cart from a place to an address costs, before checking out: nothing when a
    promotion (or ``code``) gives free delivery."""
    ship = shipping()
    place = as_uuid(place)
    with system_context(place) as there:
        if ship is None or not there.settings("commerce.delivery"):
            raise Conflict(code="no_delivery_here")
        with refusals():
            where = geo.address(address)
        weight, currency, lines = 0, "", []
        for i, c in enumerate(store().carts.of(ctx.actor.id)):
            if c.container_id != place:
                continue
            info = for_sale(c.offer_type, c.offer_id)
            currency = info["currency"]
            lines.append(pricing.line_of(i, c.offer_type, c.offer_id, info, c.quantity, Decimal(info["price"])))
            if rules.fulfilment(info["kind"]) == e.PHYSICAL:
                weight += int(Decimal(info["weight_grams"] or 0) * c.quantity)
        priced = pricing.priced(place, ctx.actor.id, currency, lines, code)
        value = sum((_line_net(x, priced) for x in lines), e.ZERO) - priced["discount"]
        found = ship.quote(place, where, weight, rules.money(max(e.ZERO, value)), currency)
    if found is None:
        raise Conflict(code="no_delivery_here")
    fee = e.ZERO if priced.get("free_delivery") else rules.money(Decimal(str(found["fee"])))
    return {"fee": fee, "eta_days": found.get("eta_days"), "currency": currency,
            "free_delivery": bool(priced.get("free_delivery"))}


def _line_net(line: dict[str, Any], priced: dict[str, Any]) -> Decimal:
    """A line's total at its sale price, if it has one."""
    sale = (priced.get("lines") or {}).get(line["key"]) or {}
    unit = Decimal(str(sale["unit_price"])) if sale.get("unit_price") is not None else line["unit_price"]
    return rules.money(min(unit, line["unit_price"]) * line["quantity"])


# Paying and fulfilling.

def pay(there: Context, order_id: Any) -> e.Order | None:
    """The order's invoice was paid (or it was free): sell the stock and start fulfilling each line."""
    s = store()
    order = s.orders.locked(as_uuid(order_id))
    if order is None or order.status != e.PLACED:
        return order
    at = now()
    order.status, order.paid_at, order.updated_at = rules.move_order(order.status, "pay"), at, at
    s.orders.save(order)
    lines = s.lines.of(order.id)
    for offer_type, these in _by_type(lines).items():
        offer(offer_type).commit(there, reference(order), these)
    there.emit(ev.OrderPaid(order=order.id, container=order.container_id, buyer=order.buyer, number=order.number,
                            total=str(order.total), currency=order.currency))
    for line in lines:
        if line.fulfilment in e.HANDED_OVER:
            _hand_over(there, order, line)
    if order.method == e.DELIVERY:
        _ship(there, order, [x for x in lines if x.fulfilment == e.PHYSICAL])
    _maybe_fulfilled(there, order)
    return order


def _hand_over(there: Context, order: e.Order, line: e.OrderLine) -> None:
    previous = line.status
    try:
        kept = offer(line.offer_type).hand_over(there, line.offer_id, order.buyer, line.quantity,
                                                line_reference(line), line.total, order.currency)
    except (Conflict, NotFound) as exc:
        line.status = e.FAILED
        line.detail = {**line.detail, "reason": exc.code}
    else:
        line.status, line.completed_at = e.COMPLETED, now()
        line.detail = {**line.detail, **(kept or {})}
    store().lines.save(line)
    _emit_line(there, order, line, previous)


def _ship(there: Context, order: e.Order, lines: list[e.OrderLine]) -> None:
    ship = shipping()
    if not lines or ship is None:
        return
    try:
        sent = ship.ship(there, {
            "id": order.id, "number": order.number, "buyer": order.buyer, "buyer_name": order.buyer_name,
            "address": order.address, "phone": order.phone, "currency": order.currency, "fee": order.shipping_fee,
            "value": sum((x.total for x in lines), e.ZERO), "pickup_code": order.pickup_code,
            "weight_grams": sum(_weight(x) for x in lines),
            "lines": [{"title": _described(x), "quantity": str(x.quantity)} for x in lines]})
    except (Conflict, Invalid) as exc:
        for line in lines:
            line.detail = {**line.detail, "reason": getattr(exc, "code", "") or "shipping_failed"}
            store().lines.save(line)
        return
    order.shipment_id, order.tracking_code = str(sent["shipment"]), str(sent.get("tracking_code") or "")
    store().orders.save(order)
    for line in lines:
        previous = line.status
        line.status = rules.move_line(line.status, "start")
        line.detail = {**line.detail, "shipment": order.shipment_id}
        store().lines.save(line)
        _emit_line(there, order, line, previous)


def _maybe_fulfilled(ctx: Context, order: e.Order) -> None:
    lines = store().lines.of(order.id)
    if order.status == e.PAID and lines and all(x.status in (e.COMPLETED, e.CANCELLED) for x in lines) and any(
            x.status == e.COMPLETED for x in lines):
        order.status = rules.move_order(order.status, "fulfil")
        order.fulfilled_at = order.updated_at = now()
        store().orders.save(order)
        ctx.emit(ev.OrderFulfilled(order=order.id, container=order.container_id, buyer=order.buyer,
                                   number=order.number))


def _paid_line(ctx: Context, line_id: Any) -> tuple[e.Order, e.OrderLine]:
    order, line = find_line(line_id, ctx.container.id)
    if order.status != e.PAID:
        raise Conflict(code="order_not_paid")
    return order, line


def step(ctx: Context, line_id: Any, action: str, *, scheduled_at: Any = None, pickup_code: str = "",
         reason: str = "") -> e.OrderLine:
    """The place moves a line on: ``start`` (a service, with when it is booked), ``ready`` (goods waiting to be
    collected), ``complete`` (collected, with the buyer's pickup code; or a service done), ``fail`` (saying why)
    or ``retry`` (a failed line again)."""
    order, line = _paid_line(ctx, line_id)
    previous = line.status
    if line.fulfilment == e.PHYSICAL and order.method == e.DELIVERY and action in ("start", "ready", "complete"):
        raise Conflict(code="delivered_by_carrier")
    if action == "ready" and line.fulfilment != e.PHYSICAL:
        raise Conflict(code="line_cannot_ready")
    if action == "complete" and line.fulfilment == e.PHYSICAL and pickup_code.strip() != order.pickup_code:
        raise Conflict(code="wrong_pickup_code")
    with refusals():
        line.status = rules.move_line(line.status, action)
        if action == "fail":
            line.detail = {**line.detail, "reason": rules.text(reason, "reason", 300, required=True)}
    if action == "start" and scheduled_at not in (None, ""):
        line.detail = {**line.detail, "scheduled_at": str(scheduled_at)}
    if line.status == e.COMPLETED:
        line.completed_at = now()
    store().lines.save(line)
    _emit_line(ctx, order, line, previous)
    if action == "retry":
        if line.fulfilment in e.HANDED_OVER:
            _hand_over(ctx, order, line)
        elif line.fulfilment == e.PHYSICAL and order.method == e.DELIVERY:
            _ship(ctx, order, [line])
    _maybe_fulfilled(ctx, order)
    return store().lines.get(line.id)


def shipment_moved(order_id: Any, shipment_id: str, status: str, note: str = "") -> bool:
    """The carrier moved the order's shipment: picked up and in transit start its lines, delivered completes
    them, failed or cancelled fails them (the place may send them again)."""
    s = store()
    try:
        order = s.orders.get(as_uuid(order_id))
    except ValueError:
        return False
    if order is None or order.status != e.PAID or order.shipment_id != str(shipment_id):
        return False
    action = {"picked_up": "start", "in_transit": "start", "delivered": "complete", "failed": "fail",
              "cancelled": "fail"}.get(status)
    if action is None:
        return False
    with system_context(order.container_id) as there:
        for line in s.lines.of(order.id):
            if line.fulfilment != e.PHYSICAL or line.status in (e.COMPLETED, e.CANCELLED, e.FAILED):
                continue
            previous = line.status
            line.status = rules.move_line(line.status, action)
            if action == "fail":
                line.detail = {**line.detail, "reason": note or status}
            if line.status == e.COMPLETED:
                line.completed_at = now()
            s.lines.save(line)
            _emit_line(there, order, line, previous)
        if action == "fail":
            order.shipment_id = ""  # sending it again makes a new shipment
            s.orders.save(order)
        _maybe_fulfilled(there, order)
    return True


# Cancelling.

def cancel(ctx: Context, order: e.Order, reason: str, *, by_buyer: bool) -> e.Order:
    """Call an order off. Before it is paid, its invoice is voided and its stock let go. Once paid only the place
    may, before anything was handed over: the stock goes back, and what was paid is owed back to the buyer."""
    with refusals():
        reason = rules.text(reason, "reason", 300, required=not by_buyer) or "Cancelled by the buyer"
    s = store()
    order = s.orders.locked(order.id)
    with system_context(order.container_id) as there:
        if order.status == e.PLACED:
            if order.invoice_id and not billing.void(there, order.invoice_id, reason):
                raise Conflict(code="order_has_payments")
            for offer_type in _by_type(s.lines.of(order.id)):
                offer(offer_type).release(there, reference(order))
        elif order.status == e.PAID:
            if by_buyer:
                raise Forbidden(code="ask_the_place")
            lines = s.lines.of(order.id)
            if any(x.status == e.COMPLETED for x in lines):
                raise Conflict(code="order_partly_fulfilled")
            ship = shipping()
            if order.shipment_id and ship is not None and not ship.cancel(there, order.shipment_id):
                raise Conflict(code="shipment_left")
            for offer_type in _by_type(lines):
                offer(offer_type).void(there, reference(order))
            order.refund_due = order.total - order.refunded
        with refusals():
            order.status = rules.move_order(order.status, "cancel")
        pricing.release(there, reference(order))
        order.cancel_reason, order.cancelled_at, order.updated_at = reason, now(), now()
        s.orders.save(order)
        for line in s.lines.of(order.id):
            if line.status != e.COMPLETED:
                line.status = e.CANCELLED
                s.lines.save(line)
        there.emit(ev.OrderCancelled(order=order.id, container=order.container_id, buyer=order.buyer,
                                     number=order.number, reason=reason, refund_due=str(order.refund_due)))
    return order


def _expire_at(order: e.Order) -> None:
    jobs.schedule(EXPIRE, {"id": str(order.id)}, container=order.container_id, at=order.expires_at,
                  key=f"{EXPIRE}:{order.id}:{order.expires_at.isoformat()}")


def _hold_until(there: Context, order: e.Order, until: datetime) -> None:
    """Keep an unpaid order and what it holds until ``until``."""
    order.expires_at = until
    store().orders.save(order)
    for offer_type in _by_type(store().lines.of(order.id)):
        offer(offer_type).extend(there, reference(order), until)
    _expire_at(order)


def others_pay(there: Context, order_id: Any) -> None:
    """Someone asked others to pay the order (Pay For Me): it keeps its stock and slots for the place's
    ``commerce.pay_for_me_days`` instead of minutes. If the request outlives that, the order is cancelled and the
    request called off, so everyone is refunded."""
    order = store().orders.locked(as_uuid(order_id))
    if order is None or order.status != e.PLACED:
        return
    days = int(there.settings("commerce.pay_for_me_days") or 3)
    until = now() + timedelta(days=days)
    if order.expires_at is None or order.expires_at < until:
        _hold_until(there, order, until)


def others_gave_up(there: Context, order_id: Any, still_waiting: bool) -> None:
    """The Pay For Me request closed without its goal: unless another is still collecting, the buyer has the usual
    minutes to pay another way before the order is cancelled."""
    order = store().orders.locked(as_uuid(order_id))
    if order is None or order.status != e.PLACED or still_waiting:
        return
    _hold_until(there, order, now() + timedelta(minutes=int(there.settings("commerce.hold_minutes") or 30)))


def expire(ctx: Context, order_id: Any) -> str:
    """An order's time to be paid ran out: cancel it if nobody paid."""
    order = store().orders.get(as_uuid(order_id))
    if order is None or order.status != e.PLACED:
        return "done"
    if order.expires_at and now() < order.expires_at:
        return "early"  # held longer: a later job comes for it
    try:
        cancel(ctx, order, "It was not paid in time.", by_buyer=False)
    except Conflict:
        return "paid_in_part"
    return "cancelled"
