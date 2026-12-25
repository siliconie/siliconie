"""Making lots, recording what happens to them, splitting and combining them, recalling them, and tracing them."""
from __future__ import annotations

from collections import deque
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Recalled
from .ports import as_uuid, now, store

MOST_REACH = 500


def lot(ctx: Context, key: Any, *, lock: bool = False) -> e.Lot:
    k = as_uuid(key, "lot") or UUID(int=0)
    x = store().lots.locked(k) if lock else store().lots.get(k)
    if x is None or x.container_id != ctx.container.id:
        raise Refused("no_such_lot")
    return x


def _record(ctx: Context | None, x: e.Lot, kind: str, data: dict[str, Any] | None = None, note: str = "",
            by: UUID | None = None) -> e.Event:
    history = store().events.of(x.id)
    ev = e.Event(id=new_id(), lot_id=x.id, container_id=x.container_id, seq=len(history) + 1, kind=kind,
                 at=now().replace(microsecond=0), by=by if by is not None else (ctx.actor.id if ctx else None),
                 data=dict(data or {}), note=note, prev=history[-1].hash if history else "")
    ev.hash = rules.seal(ev)
    store().events.add(ev)
    return ev


def _new(ctx: Context, given: dict[str, Any], quantity: Decimal) -> e.Lot:
    for _ in range(5):
        c = rules.code()
        if store().lots.by_code(c) is None:
            break
    attributes = given.get("attributes") or {}
    if not isinstance(attributes, dict) or len(attributes) > 40:
        raise Rejected("attributes", "invalid")
    lat, lng = given.get("lat"), given.get("lng")
    if (lat is None) != (lng is None) or (lat is not None and not (-90 <= float(lat) <= 90 and
                                                                   -180 <= float(lng) <= 180)):
        raise Rejected("lat", "invalid")
    x = e.Lot(id=new_id(), container_id=ctx.container.id, code=c,
              product=rules.text(given.get("product"), "product", 160, needed=True), quantity=quantity,
              unit=rules.text(given.get("unit") or "kg", "unit", 20), origin=rules.text(given.get("origin"), "origin", 200),
              region=rules.text(given.get("region"), "region", 80), lat=float(lat) if lat is not None else None,
              lng=float(lng) if lng is not None else None,
              attributes={rules.text(k, "attributes", 60): rules.text(v, "attributes", 300) for k, v in attributes.items()},
              public=bool(given.get("public", False)), created_by=ctx.actor.id, created_at=now())
    store().lots.add(x)
    return x


def create(ctx: Context, given: dict[str, Any]) -> e.Lot:
    x = _new(ctx, given, rules.qty(given.get("quantity"), "quantity"))
    _record(ctx, x, e.CREATED, {"quantity": str(x.quantity), "unit": x.unit, "origin": x.origin},
            rules.text(given.get("note"), "note", 500))
    ctx.changed("lots.lot", resource=x.id)
    return x


def record(ctx: Context, key: Any, kind: str, given: dict[str, Any]) -> e.Event:
    x = lot(ctx, key, lock=True)
    if kind not in e.KINDS:
        raise Rejected("kind", "invalid_lot_event")
    if x.status != e.ACTIVE:
        raise Refused("lot_not_active")
    data = given.get("data") or {}
    if not isinstance(data, dict) or len(data) > 40:
        raise Rejected("data", "invalid")
    data = {rules.text(k, "data", 60): rules.text(v, "data", 300) for k, v in data.items()}
    if kind in e.TAKES:
        took = rules.qty(given.get("quantity"), "quantity")
        if took > x.quantity:
            raise Rejected("quantity", "more_than_the_lot")
        x.quantity -= took
        data["quantity"] = str(took)
        if x.quantity == 0:
            x.status = e.USED
        store().lots.save(x)
    ev = _record(ctx, x, kind, data, rules.text(given.get("note"), "note", 500))
    ctx.changed("lots.lot", resource=x.id)
    return ev


def split(ctx: Context, key: Any, parts: Any, note: str = "") -> list[e.Lot]:
    x = lot(ctx, key, lock=True)
    if x.status != e.ACTIVE:
        raise Refused("lot_not_active")
    if not isinstance(parts, list) or not parts or len(parts) > e.MOST_PARTS:
        raise Rejected("parts", "invalid_lot_parts")
    sizes = [rules.qty(p.get("quantity") if isinstance(p, dict) else None, "parts") for p in parts]
    if sum(sizes) > x.quantity:
        raise Rejected("parts", "more_than_the_lot")
    made = []
    for size, p in zip(sizes, parts):
        child = _new(ctx, {"product": p.get("product") or x.product, "unit": x.unit, "origin": x.origin,
                           "region": x.region, "lat": x.lat, "lng": x.lng, "attributes": x.attributes,
                           "public": x.public}, size)
        store().links.add(e.Link(parent_id=x.id, child_id=child.id, kind="split", quantity=size))
        _record(ctx, child, e.CREATED, {"quantity": str(size), "from": x.code, "how": "split"},
                rules.text(p.get("note"), "note", 500))
        made.append(child)
    x.quantity -= sum(sizes)
    if x.quantity == 0:
        x.status = e.USED
    store().lots.save(x)
    _record(ctx, x, e.SPLIT, {"into": [c.code for c in made], "quantities": [str(s) for s in sizes]},
            rules.text(note, "note", 500))
    ctx.changed("lots.lot", resource=x.id)
    return made


def combine(ctx: Context, given: dict[str, Any]) -> e.Lot:
    """Merge lots of the same thing, or process lots into a new product: what each gives goes into one new lot."""
    how = given.get("how") or "merge"
    if how not in ("merge", "process"):
        raise Rejected("how", "invalid_lot_link")
    raw = given.get("inputs")
    if not isinstance(raw, list) or not raw or len(raw) > e.MOST_PARTS:
        raise Rejected("inputs", "invalid_lot_parts")
    keys = sorted({str(as_uuid(i.get("lot") if isinstance(i, dict) else None, "inputs")) for i in raw})
    if len(keys) != len(raw):
        raise Rejected("inputs", "invalid_lot_parts")
    taken: list[tuple[e.Lot, Decimal]] = []
    for i in sorted(raw, key=lambda i: str(i["lot"])):  # one order, so two at once can't deadlock
        x = lot(ctx, i["lot"], lock=True)
        if x.status != e.ACTIVE:
            raise Refused("lot_not_active")
        size = rules.qty(i.get("quantity", x.quantity), "inputs")
        if size > x.quantity:
            raise Rejected("inputs", "more_than_the_lot")
        taken.append((x, size))
    first = taken[0][0]
    if how == "merge" and len({x.unit for x, _ in taken}) > 1:
        raise Rejected("inputs", "lots_not_alike")
    out_qty = rules.qty(given.get("quantity"), "quantity") if how == "process" or given.get("quantity") \
        else sum(s for _, s in taken)
    made = _new(ctx, {"product": given.get("product") or first.product, "unit": given.get("unit") or first.unit,
                      "origin": given.get("origin") or "", "region": given.get("region") or "",
                      "attributes": given.get("attributes") or {}, "public": given.get("public", first.public)},
                out_qty)
    note = rules.text(given.get("note"), "note", 500)
    for x, size in taken:
        store().links.add(e.Link(parent_id=x.id, child_id=made.id, kind=how, quantity=size))
        x.quantity -= size
        if x.quantity == 0:
            x.status = e.USED
        store().lots.save(x)
        _record(ctx, x, e.COMBINED, {"into": made.code, "quantity": str(size), "how": how}, note)
    _record(ctx, made, e.CREATED, {"quantity": str(out_qty), "from": [x.code for x, _ in taken], "how": how}, note)
    ctx.changed("lots.lot", resource=made.id)
    return made


def reach(start: UUID, way: str) -> list[UUID]:
    """Every lot made from ``start`` (way "down"), or that went into it ("up"), nearest first."""
    seen, out, todo = {start}, [], deque([start])
    while todo and len(out) < MOST_REACH:
        here = todo.popleft()
        step = store().links.children(here) if way == "down" else store().links.parents(here)
        for link in step:
            nxt = link.child_id if way == "down" else link.parent_id
            if nxt not in seen:
                seen.add(nxt)
                out.append(nxt)
                todo.append(nxt)
    return out


def recall(ctx: Context, key: Any, reason: str) -> list[e.Lot]:
    x = lot(ctx, key)
    reason = rules.text(reason, "reason", 500, needed=True)
    hit = []
    for k in [x.id, *reach(x.id, "down")]:
        y = store().lots.locked(k)
        if y is None or y.status == e.RECALLED:
            continue
        y.status = e.RECALLED
        store().lots.save(y)
        _record(ctx, y, e.RECALL, {"because_of": x.code}, reason)
        hit.append(y)
    ctx.emit(Recalled(lot=x.id, container=x.container_id, code=x.code, product=x.product, reason=reason,
                      lots=[y.id for y in hit], by=ctx.actor.id))
    ctx.changed("lots.lot", resource=x.id)
    return hit
