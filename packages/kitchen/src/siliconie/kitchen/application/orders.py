"""Taking orders, moving them through the kitchen, paying, and the day's figures."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain.errors import Refused, Rejected
from .events import Ready, Served
from .ports import as_uuid, dishes, now, store, zone

CENT = Decimal("0.01")


def _text(value: Any, name: str, limit: int) -> str:
    out = " ".join(str(value or "").split())
    if len(out) > limit:
        raise Rejected(name, "too_long")
    return out


def order(ctx: Context, key: Any, *, lock: bool = False) -> e.Order:
    k = as_uuid(key, "order") or UUID(int=0)
    x = store().orders.locked(k) if lock else store().orders.get(k)
    if x is None or x.container_id != ctx.container.id:
        raise Refused("no_such_kitchen_order")
    return x


def _lines(ctx: Context, raw: Any) -> list[dict]:
    if not isinstance(raw, list) or not raw or len(raw) > e.MOST_LINES:
        raise Rejected("lines", "invalid_order_lines")
    out = []
    for x in raw:
        if not isinstance(x, dict):
            raise Rejected("lines", "invalid_order_lines")
        dish = dishes().dish(ctx.container.id, as_uuid(x.get("recipe"), "lines") or UUID(int=0))
        if dish is None or not dish["active"]:
            raise Rejected("lines", "no_such_dish")
        try:
            qty = Decimal(str(x.get("quantity", 1))).quantize(Decimal("0.001"))
        except (InvalidOperation, ValueError):
            raise Rejected("lines", "invalid_order_lines") from None
        if qty <= 0 or qty > 1000:
            raise Rejected("lines", "invalid_order_lines")
        out.append({"recipe": str(dish["id"]), "name": dish["name"], "quantity": str(qty),
                    "price": str(Decimal(dish["price"]).quantize(CENT)),
                    "cost": str(Decimal(dish["portion_cost"]).quantize(CENT)),
                    "note": _text(x.get("note"), "lines", 200)})
    return out


def take(ctx: Context, given: dict[str, Any]) -> e.Order:
    reference = _text(given.get("reference"), "reference", 64)
    if reference:
        found = store().orders.with_reference(ctx.container.id, reference)
        if found is not None:
            return found
    channel = given.get("channel") or "dine_in"
    if channel not in e.CHANNELS:
        raise Rejected("channel", "invalid_order_channel")
    lines = _lines(ctx, given.get("lines"))
    x = e.Order(id=new_id(), container_id=ctx.container.id, number=store().orders.next_number(ctx.container.id),
                channel=channel, label=_text(given.get("label"), "label", 80), note=_text(given.get("note"), "note", 300),
                lines=lines, reference=reference, taken_by=ctx.actor.id, created_at=now())
    x.total = sum((Decimal(y["price"]) * Decimal(y["quantity"]) for y in lines), Decimal("0")).quantize(CENT)
    x.cost = sum((Decimal(y["cost"]) * Decimal(y["quantity"]) for y in lines), Decimal("0")).quantize(CENT)
    store().orders.add(x)
    ctx.changed("kitchen.order", resource=x.id)
    return x


def move(ctx: Context, key: Any, to: str, reason: str = "") -> e.Order:
    x = order(ctx, key, lock=True)
    if to not in e.MOVES:
        raise Rejected("to", "invalid_order_status")
    if to == x.status:
        return x
    if to not in e.MOVES[x.status]:
        raise Refused("order_cannot_move_so")
    if to == e.CANCELLED:
        if x.paid:
            raise Refused("paid_order_not_cancelled")
        x.cancel_reason = _text(reason, "reason", 300)
    x.status = to
    if to == e.READY:
        x.ready_at = now()
    if to == e.SERVED:
        x.served_at = now()
    store().orders.save(x)
    if to == e.READY:
        ctx.emit(Ready(order=x.id, container=x.container_id, number=x.number, label=x.label, taken_by=x.taken_by))
    if to == e.SERVED:
        ctx.emit(Served(order=x.id, container=x.container_id, number=x.number, total=str(x.total)))
    ctx.changed("kitchen.order", resource=x.id)
    return x


def pay(ctx: Context, key: Any, method: str) -> e.Order:
    x = order(ctx, key, lock=True)
    if x.status == e.CANCELLED:
        raise Refused("kitchen_order_cancelled")
    if x.paid:
        raise Refused("kitchen_order_paid")
    if method not in e.METHODS:
        raise Rejected("method", "invalid_order_method")
    x.paid, x.method = True, method
    store().orders.save(x)
    ctx.changed("kitchen.order", resource=x.id)
    return x


def _bounds(ctx: Context, day: date) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time(0), tzinfo=zone(ctx))
    return start, start + timedelta(days=1)


def day_orders(ctx: Context, day: date, statuses: tuple[str, ...] = ()) -> list[e.Order]:
    since, until = _bounds(ctx, day)
    return store().orders.of(ctx.container.id, statuses=statuses, since=since, until=until)


def summary(ctx: Context, day: date) -> dict[str, Any]:
    found = day_orders(ctx, day)
    live = [x for x in found if x.status != e.CANCELLED]
    paid = [x for x in live if x.paid]
    takings = sum((x.total for x in paid), Decimal("0.00"))
    cost = sum((x.cost for x in paid), Decimal("0.00"))
    by_channel: dict[str, int] = {}
    by_method: dict[str, Decimal] = {}
    dishes_: dict[str, Decimal] = {}
    for x in live:
        by_channel[x.channel] = by_channel.get(x.channel, 0) + 1
        for y in x.lines:
            dishes_[y["name"]] = dishes_.get(y["name"], Decimal("0")) + Decimal(y["quantity"])
    for x in paid:
        by_method[x.method] = by_method.get(x.method, Decimal("0.00")) + x.total
    times = [(x.ready_at - x.created_at).total_seconds() / 60 for x in live if x.ready_at and x.created_at]
    return {"day": day, "orders": len(live), "open": sum(1 for x in live if x.status in e.OPEN),
            "served": sum(1 for x in live if x.status == e.SERVED),
            "cancelled": sum(1 for x in found if x.status == e.CANCELLED),
            "unpaid": sum((x.total for x in live if not x.paid), Decimal("0.00")),
            "takings": takings, "cost": cost, "margin": takings - cost,
            "by_channel": by_channel, "by_method": {k: str(v) for k, v in by_method.items()},
            "minutes_to_ready": round(sum(times) / len(times)) if times else None,
            "top_dishes": [{"name": k, "quantity": str(v)} for k, v in
                           sorted(dishes_.items(), key=lambda kv: (-kv[1], kv[0]))[:10]]}
