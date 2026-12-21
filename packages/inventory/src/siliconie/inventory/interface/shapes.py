"""How inventory's records are shown. A cost is shown only to people who may see costs (``costs``)."""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from ..domain import entities as e
from ..domain import rules


def money(value: Decimal | None) -> str | None:
    return None if value is None else str(Decimal(value).quantize(Decimal("0.01")))


def qty(value: Decimal | None) -> str | None:
    if value is None:
        return None
    found = Decimal(value).normalize()
    return format(found, "f") if found == found.to_integral() else str(found)


def inventory(x: e.Inventory, count: int | None = None) -> dict[str, Any]:
    out = {"id": x.id, "name": x.name, "main": x.main, "position": x.position}
    if count is not None:
        out["items"] = count
    return out


def category(c: e.Category, count: int | None = None) -> dict[str, Any]:
    out = {"id": c.id, "inventory": c.inventory_id, "parent": c.parent_id, "name": c.name, "position": c.position}
    if count is not None:
        out["items"] = count
    return out


def field(f: e.Field) -> dict[str, Any]:
    return {"id": f.id, "key": f.key, "label": f.label, "kind": f.kind, "choices": f.choices,
            "required": f.required, "position": f.position}


def variant(v: e.Variant, item: e.Item, *, costs: bool = False, stock: bool = True) -> dict[str, Any]:
    out = {"id": v.id, "options": v.options, "sku": v.sku, "barcode": v.barcode, "default": v.default,
           "active": v.active, "position": v.position, "base_price": money(v.base_price),
           "discount_percent": str(v.discount_percent), "tax_rate": str(v.tax_rate),
           "transport": money(v.transport), "price": money(v.price), "currency": item.currency,
           "picture": v.picture or None,
           "media": [m["file"] for m in rules.media_for(item.media, v.options, item.attributes) if m.get("match")]}
    if stock and item.tracked:
        out.update({"on_hand": qty(v.on_hand), "reserved": qty(v.reserved), "available": qty(v.available),
                    "reorder_level": qty(v.reorder_level), "level": rules.level(v.on_hand, v.reorder_level)})
    if costs:
        out["cost"] = money(v.cost)
    return out


def brief(item: e.Item, variants: list[e.Variant], *, costs: bool = False) -> dict[str, Any]:
    prices = [v.price for v in variants if v.active] or [e.MONEY_ZERO]
    out = {"id": item.id, "title": item.title, "kind": item.kind, "status": item.status,
           "inventory": item.inventory_id, "category": item.category_id, "currency": item.currency,
           "price": money(min(prices)), "price_to": money(max(prices)) if len(set(prices)) > 1 else None,
           "picture": item.pictures[0] if item.pictures else None, "tracked": item.tracked,
           "bundle": item.bundle, "variants": len(variants), "updated_at": item.updated_at,
           # what a till or a cart sells when the buyer picks no options
           "variant": next((v.id for v in variants if v.default), variants[0].id if variants else None)}
    if item.tracked:
        on_hand = sum((v.on_hand for v in variants), e.ZERO)
        levels = [rules.level(v.on_hand, v.reorder_level) for v in variants if v.active]
        out.update({"on_hand": qty(on_hand),
                    "level": e.OUT if e.OUT in levels else e.LOW if e.LOW in levels else e.OK})
    if costs:
        costed = [v.cost for v in variants if v.cost is not None]
        out["cost"] = money(min(costed)) if costed else None
    return out


def item(x: e.Item, variants: list[e.Variant], deliverables: list[e.Deliverable], *, costs: bool = False,
         components: list[dict[str, Any]] | None = None, stock: bool = True) -> dict[str, Any]:
    return {**brief(x, variants, costs=costs), "description": x.description, "pictures": x.pictures,
            "media": [dict(m) for m in x.media],
            "tags": x.tags, "brand": x.brand, "unit": x.unit, "attributes": x.attributes, "options": x.options,
            "batches": x.batches, "details": x.details, "components": components or [],
            "variants": [variant(v, x, costs=costs, stock=stock) for v in variants],
            "deliverables": [deliverable(d) for d in deliverables], "created_at": x.created_at,
            "published_at": x.published_at}


def deliverable(d: e.Deliverable, keys: tuple[int, int] | None = None) -> dict[str, Any]:
    out = {"id": d.id, "kind": d.kind, "label": d.label, "variant": d.variant_id, "file": d.file_id,
           "url": d.url or None, "downloads": d.downloads, "days": d.days}
    if keys is not None:
        out["keys_left"], out["keys_given"] = keys
    return out


def price_change(p: e.PriceChange, *, costs: bool = False) -> dict[str, Any]:
    out = {"id": p.id, "base_price": money(p.base_price), "discount_percent": str(p.discount_percent),
           "tax_rate": str(p.tax_rate), "transport": money(p.transport), "price": money(p.price), "by": p.by,
           "at": p.at, "note": p.note}
    if costs:
        out["cost"] = money(p.cost)
    return out


def movement(m: e.Movement) -> dict[str, Any]:
    return {"id": m.id, "variant": m.variant_id, "kind": m.kind, "delta": qty(m.delta),
            "balance_after": qty(m.balance_after), "batch": m.batch_id, "reference": m.reference, "note": m.note,
            "by": m.by, "at": m.at}


def batch(b: e.Batch) -> dict[str, Any]:
    return {"id": b.id, "variant": b.variant_id, "lot": b.lot, "expiry_date": b.expiry_date,
            "on_hand": qty(b.on_hand)}


def reservation(r: e.Reservation) -> dict[str, Any]:
    return {"id": r.id, "variant": r.variant_id, "quantity": qty(r.quantity), "expires_at": r.expires_at,
            "status": r.status}


def grant(g: e.Grant, item_: e.Item | None, d: e.Deliverable | None) -> dict[str, Any]:
    return {"id": g.id, "item": g.item_id, "title": item_.title if item_ else "", "place": g.container_id,
            "kind": d.kind if d else e.KEYS, "label": d.label if d else "", "downloads": g.downloads,
            "downloads_allowed": d.downloads if d else None, "expires_at": g.expires_at, "at": g.created_at}


def booking(b: e.Booking) -> dict[str, Any]:
    return {"id": b.id, "item": b.item_id, "variant": b.variant_id, "starts_at": b.starts_at, "ends_at": b.ends_at,
            "quantity": qty(b.quantity), "reference": b.reference, "person": b.person, "status": b.status}
