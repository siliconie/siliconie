"""A person's data in commerce: what they ordered and the reviews they wrote. Orders stay with the places that sold
them, for their books, without the buyer's name, address or phone."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    s = store()
    orders = s.orders.all_of_buyer(person)
    lines = s.lines.of_orders([o.id for o in orders])
    return {
        "orders": [{"number": o.number, "place": str(o.container_id), "status": o.status, "total": str(o.total),
                    "currency": o.currency, "placed_at": o.placed_at.isoformat() if o.placed_at else None,
                    "address": o.address, "phone": o.phone,
                    "lines": [{"title": x.title, "quantity": str(x.quantity), "total": str(x.total)}
                              for x in lines if x.order_id == o.id]} for o in orders],
        "cart": [{"offer_type": x.offer_type, "offer": str(x.offer_id), "quantity": str(x.quantity)}
                 for x in s.carts.of(person)],
        "reviews": [{"item": str(r.item_id), "rating": r.rating, "comment": r.comment}
                    for r in s.reviews.all_by(person)],
    }


def erase(ctx: Context, person: UUID) -> int:
    s = store()
    count = 0
    for o in s.orders.all_of_buyer(person):
        o.buyer_name, o.address, o.phone, o.note = "", {}, "", ""
        s.orders.save(o)
        count += 1
    cart = s.carts.of(person)
    s.carts.delete([x.id for x in cart])
    return count + len(cart) + s.reviews.forget(person)
