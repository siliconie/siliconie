"""Stock: what is on hand, every movement of it, batches with expiry dates, and reservations while a buyer pays.

Only tracked items keep stock. On hand is the sum of the ledger, which is never changed afterwards. Selling never
blocks on the book unless the place says so (``inventory.refuse_when_out``): a place sells what is on the shelf, so
on hand may go below zero and shows ``out`` until someone counts. Low and out are announced once each time they are
crossed.

A RESERVATION holds stock for a reference (such as an order) until it expires, is released, or is committed, which
records the sale. Reserving the same reference again answers what it already holds. A bundle reserves and moves its
parts.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, Invalid, NotFound, jobs, new_id, types

from ..domain import entities as e
from ..domain import rules
from . import events as ev
from .ports import now, refusals, require_entitled, store

EXPIRE = "inventory.reservation.expire"
EXPIRING = "inventory.batch.warn"
MAX_MINUTES = 7 * 24 * 60


def _actor(ctx: Context) -> UUID | None:
    actor = getattr(ctx, "actor", None)
    return actor.id if actor is not None and types.is_a(getattr(actor, "kind", "person"), "person") else None


def _tracked(ctx: Context, variant_id: UUID) -> tuple[e.Item, e.Variant]:
    s = store()
    v = s.variants.locked(variant_id)
    if v is None or v.container_id != ctx.container.id:
        raise NotFound(code="variant_not_found")
    item = s.items.get(v.item_id)
    if item is None or not item.tracked:
        raise Conflict(code="stock_not_tracked")
    return item, v


def _alert(ctx: Context, item: e.Item, v: e.Variant) -> None:
    found = rules.level(v.on_hand, v.reorder_level)
    if found == v.alerted:
        return
    v.alerted = found
    if found == e.OUT:
        ctx.emit(ev.StockOut(variant=v.id, item=item.id, container=item.container_id, title=_title(item, v)))
    elif found == e.LOW:
        ctx.emit(ev.StockLow(variant=v.id, item=item.id, container=item.container_id, title=_title(item, v),
                             on_hand=str(v.on_hand), reorder_level=str(v.reorder_level)))


def _title(item: e.Item, v: e.Variant) -> str:
    return item.title if not v.options else f"{item.title} ({', '.join(v.options.values())})"


def _batch(ctx: Context, item: e.Item, v: e.Variant, lot: Any, expiry: Any, *, make: bool) -> e.Batch | None:
    if not lot:
        return None
    with refusals():
        lot = rules.text(lot, "lot", 64, required=True)
    s = store()
    found = s.batches.find(v.id, lot)
    if found is None:
        if not make:
            raise NotFound(code="batch_not_found")
        when = None
        if expiry not in (None, ""):
            try:
                when = expiry if isinstance(expiry, date) else date.fromisoformat(str(expiry))
            except ValueError:
                raise Invalid(fields={"expiry_date": "invalid_date"}) from None
        found = e.Batch(id=new_id(), variant_id=v.id, container_id=v.container_id, lot=lot, expiry_date=when,
                        created_at=now())
        s.batches.add(found)
        if when is not None:
            days = int(ctx.settings("inventory.expiry_warn_days") or 0)
            at = datetime.combine(when - timedelta(days=days), time(6), tzinfo=timezone.utc)
            jobs.schedule(EXPIRING, {"id": str(found.id)}, container=v.container_id, at=max(at, now()),
                          key=f"inventory:expiring:{found.id}")
    return found


def _ledger(ctx: Context, item: e.Item, v: e.Variant, kind: str, delta: Decimal, batch: e.Batch | None,
            reference: str, note: str) -> e.Movement:
    s = store()
    v.on_hand += delta
    if batch is not None:
        batch.on_hand += delta
        s.batches.save(batch)
    found = e.Movement(id=new_id(), variant_id=v.id, container_id=v.container_id, kind=kind, delta=delta,
                       balance_after=v.on_hand, batch_id=batch.id if batch else None, reference=reference[:80],
                       note=note[:200], by=_actor(ctx), at=now())
    s.movements.add(found)
    return found


def _apply(ctx: Context, item: e.Item, v: e.Variant, kind: str, delta: Decimal, *, lot: Any = None,
           expiry: Any = None, reference: str = "", note: str = "") -> list[e.Movement]:
    """Record a change of on hand: into one batch, or out of batches first-expiring-first-out."""
    out: list[e.Movement] = []
    if item.batches:
        if delta > 0:
            batch = _batch(ctx, item, v, lot, expiry, make=True)
            if batch is None:
                raise Invalid(fields={"lot": "required"})
            out.append(_ledger(ctx, item, v, kind, delta, batch, reference, note))
        elif lot:
            out.append(_ledger(ctx, item, v, kind, delta, _batch(ctx, item, v, lot, None, make=False), reference,
                               note))
        else:
            parts = rules.first_expiring(store().batches.of(v.id), -delta)
            if not parts:
                out.append(_ledger(ctx, item, v, kind, delta, None, reference, note))
            for batch, take in parts:
                out.append(_ledger(ctx, item, v, kind, -take, batch, reference, note))
    else:
        out.append(_ledger(ctx, item, v, kind, delta, None, reference, note))
    _alert(ctx, item, v)
    store().variants.save(v)
    for m in out:
        ctx.emit(ev.StockMoved(variant=v.id, item=item.id, container=item.container_id, kind=kind,
                               delta=str(m.delta), on_hand=str(m.balance_after), reference=m.reference))
    return out


def move(ctx: Context, variant_id: UUID, kind: str, quantity: Any, *, note: str = "", lot: Any = None,
         expiry: Any = None, reference: str = "") -> list[e.Movement]:
    """Record stock by hand: a receipt, a return or a write-off (``waste``) of a quantity above zero, or an
    adjustment up or down. The opening quantity of a new variant comes through here too."""
    require_entitled(ctx)
    if kind not in (*e.MANUAL, e.OPENING):
        raise Invalid(fields={"kind": "invalid"})
    with refusals():
        q = rules.quantity(quantity, positive=kind != e.ADJUSTMENT)
        note = rules.text(note, "note", 200)
    if q == 0:
        raise Invalid(fields={"quantity": "invalid_quantity"})
    item, v = _tracked(ctx, variant_id)
    delta = -q if kind in e.TAKING else q
    return _apply(ctx, item, v, kind, delta, lot=lot, expiry=expiry, reference=reference, note=note)


def count(ctx: Context, variant_id: UUID, counted: Any, *, lot: Any = None, note: str = "") -> list[e.Movement]:
    """Say what a count found on the shelf: the ledger moves by the difference. With batches, count one lot."""
    require_entitled(ctx)
    with refusals():
        found = rules.quantity(counted, "quantity", allow_zero=True)
        note = rules.text(note, "note", 200)
    item, v = _tracked(ctx, variant_id)
    if item.batches:
        if not lot:
            raise Invalid(fields={"lot": "required"})
        batch = _batch(ctx, item, v, lot, None, make=True)
        delta = found - batch.on_hand
        if delta == 0:
            return []
        out = [_ledger(ctx, item, v, e.COUNT, delta, batch, "", note)]
        _alert(ctx, item, v)
        store().variants.save(v)
        ctx.emit(ev.StockMoved(variant=v.id, item=item.id, container=item.container_id, kind=e.COUNT,
                               delta=str(delta), on_hand=str(v.on_hand)))
        return out
    delta = found - v.on_hand
    if delta == 0:
        return []
    return _apply(ctx, item, v, e.COUNT, delta, note=note)


def transfer(ctx: Context, source: UUID, target: UUID, quantity: Any, *, note: str = "", lot: Any = None,
             target_lot: Any = None, expiry: Any = None) -> list[e.Movement]:
    """Move stock from one variant to another of the place, such as the same product kept in another
    inventory."""
    require_entitled(ctx)
    if source == target:
        raise Invalid(fields={"target": "invalid"})
    with refusals():
        q = rules.quantity(quantity)
        note = rules.text(note, "note", 200)
    first, second = sorted([source, target], key=str)  # lock in one order, so two transfers never wait on each other
    _tracked(ctx, first)
    _tracked(ctx, second)
    item, v = _tracked(ctx, source)
    to_item, to = _tracked(ctx, target)
    reference = f"transfer:{new_id()}"
    out = _apply(ctx, item, v, e.TRANSFER_OUT, -q, lot=lot, reference=reference, note=note)
    if to_item.batches and not target_lot:
        target_lot = lot or (store().batches.get(out[0].batch_id).lot if out and out[0].batch_id else None)
        if expiry is None and out and out[0].batch_id:
            expiry = store().batches.get(out[0].batch_id).expiry_date
    return out + _apply(ctx, to_item, to, e.TRANSFER_IN, q, lot=target_lot, expiry=expiry, reference=reference,
                        note=note)


def ledger(ctx: Context, variant_id: UUID, before: str | None, limit: int) -> list[e.Movement]:
    v = store().variants.get(variant_id)
    if v is None or v.container_id != ctx.container.id:
        raise NotFound(code="variant_not_found")
    return store().movements.page(v.id, before, limit)


def batches(ctx: Context, variant_id: UUID) -> list[e.Batch]:
    v = store().variants.get(variant_id)
    if v is None or v.container_id != ctx.container.id:
        raise NotFound(code="variant_not_found")
    return store().batches.of(v.id)


def expiring(ctx: Context, days: int) -> list[e.Batch]:
    return store().batches.expiring(ctx.container.id, now().date() + timedelta(days=max(days, 0)))


def value(ctx: Context) -> dict[str, dict[str, Decimal]]:
    return store().variants.value(ctx.container.id)


def warn_expiring(ctx: Context, batch_id: UUID) -> str:
    """A job: tell the place a batch is about to expire, if any of it is left."""
    s = store()
    b = s.batches.get(batch_id)
    if b is None or b.on_hand <= 0 or b.expiry_date is None:
        return "nothing_left"
    v = s.variants.get(b.variant_id)
    item = s.items.get(v.item_id) if v else None
    if item is None or item.status == e.ARCHIVED:
        return "gone"
    ctx.emit(ev.BatchExpiring(batch=b.id, variant=b.variant_id, item=item.id, container=b.container_id,
                              title=_title(item, v), lot=b.lot, expiry_date=b.expiry_date.isoformat(),
                              on_hand=str(b.on_hand)))
    return "warned"


# Reservations, for the package that sells (through the API).

def _lines(ctx: Context, lines: list[dict[str, Any]]) -> list[tuple[e.Item, e.Variant, Decimal]]:
    """What lines move: each variant of the place with its quantity; a bundle is its parts, times the quantity."""
    s = store()
    out: list[tuple[e.Item, e.Variant, Decimal]] = []
    for i, line in enumerate(lines):
        try:
            vid = UUID(str(line.get("variant")))
        except (ValueError, AttributeError):
            raise Invalid(fields={f"lines.{i}.variant": "invalid"}) from None
        with refusals():
            q = rules.quantity(line.get("quantity", 1), f"lines.{i}.quantity")
        v = s.variants.get(vid)
        item = s.items.get(v.item_id) if v is not None else None
        if v is None or item is None or v.container_id != ctx.container.id:
            raise NotFound(code="variant_not_found")
        if item.status != e.ACTIVE or not v.active:
            raise Conflict(code="item_not_for_sale")
        if item.bundle:
            parts = s.variants.many([UUID(c["variant"]) for c in item.components])
            for c in item.components:
                pv = parts.get(UUID(c["variant"]))
                if pv is None:
                    raise Conflict(code="item_not_for_sale")
                out.append((s.items.get(pv.item_id), pv, q * Decimal(c["quantity"])))
        else:
            out.append((item, v, q))
    return out


def reserve(ctx: Context, lines: list[dict[str, Any]], reference: str, minutes: int) -> list[e.Reservation]:
    """Hold stock for ``reference`` for some minutes. All lines are held or none."""
    s = store()
    held = s.reservations.held(ctx.container.id, reference)
    if held:
        return held
    if not reference or len(reference) > 80:
        raise Invalid(fields={"reference": "invalid"})
    minutes = min(max(int(minutes), 1), MAX_MINUTES)
    refuse = bool(ctx.settings("inventory.refuse_when_out"))
    at = now()
    until = at + timedelta(minutes=minutes)
    out: list[e.Reservation] = []
    for item, v, q in _lines(ctx, lines):
        if not item.tracked:
            continue
        v = s.variants.locked(v.id)
        if refuse and v.available < q:
            raise Conflict(code="out_of_stock")
        v.reserved += q
        s.variants.save(v)
        r = e.Reservation(id=new_id(), container_id=ctx.container.id, reference=reference, variant_id=v.id,
                          quantity=q, expires_at=until, created_at=at)
        s.reservations.add(r)
        out.append(r)
    if out:
        jobs.schedule(EXPIRE, {"reference": reference}, container=ctx.container.id, at=until,
                      key=f"inventory:expire:{ctx.container.id}:{reference}")
    return out


def _unhold(r: e.Reservation, status: str) -> e.Variant | None:
    s = store()
    v = s.variants.locked(r.variant_id)
    if v is not None:
        v.reserved = max(v.reserved - r.quantity, e.ZERO)
        s.variants.save(v)
    r.status = status
    s.reservations.save(r)
    return v


def extend(ctx: Context, reference: str, until: datetime) -> int:
    """Keep what a reference holds until ``until`` (at most a week from now), such as an order waiting while others
    pay for it. Its booked slots' holds move too. Answers how many holds moved."""
    from . import bookings

    until = min(until, now() + timedelta(minutes=MAX_MINUTES))
    moved = 0
    s = store()
    for r in s.reservations.held(ctx.container.id, reference):
        r.expires_at = until
        s.reservations.save(r)
        moved += 1
    if moved:
        jobs.schedule(EXPIRE, {"reference": reference}, container=ctx.container.id, at=until,
                      key=f"inventory:expire:{ctx.container.id}:{reference}:{until.isoformat()}")
    return moved + bookings.extend(ctx, reference, until)


def release(ctx: Context, reference: str, *, only_expired: bool = False) -> int:
    """Let go of what a reference holds. Answers how many lines were released."""
    gone = 0
    for r in store().reservations.held(ctx.container.id, reference):
        if only_expired and r.expires_at > now():
            continue
        _unhold(r, e.RELEASED)
        gone += 1
    return gone


def commit(ctx: Context, reference: str, lines: list[dict[str, Any]] | None = None) -> list[e.Movement]:
    """Record the sale of what a reference holds. With nothing held, ``lines`` are sold at once, such as at the
    counter. Committing the same reference again does nothing."""
    s = store()
    if s.movements.by_reference(ctx.container.id, reference, e.SALE):
        return []
    held = s.reservations.held(ctx.container.id, reference)
    out: list[e.Movement] = []
    if held:
        for r in held:
            v = _unhold(r, e.COMMITTED)
            item = s.items.get(v.item_id)
            if item.tracked:
                out += _apply(ctx, item, v, e.SALE, -r.quantity, reference=reference)
        return out
    for item, v, q in _lines(ctx, lines or []):
        if item.tracked:
            if bool(ctx.settings("inventory.refuse_when_out")) and v.available < q:
                raise Conflict(code="out_of_stock")
            out += _apply(ctx, item, s.variants.locked(v.id), e.SALE, -q, reference=reference)
    return out


def void(ctx: Context, reference: str) -> list[e.Movement]:
    """Put back what a sale took, such as when it is refunded before delivery. Once for each sale."""
    s = store()
    if s.movements.by_reference(ctx.container.id, reference, e.SALE_VOID):
        return []
    out: list[e.Movement] = []
    for m in s.movements.by_reference(ctx.container.id, reference, e.SALE):
        v = s.variants.locked(m.variant_id)
        item = s.items.get(v.item_id)
        batch = s.batches.get(m.batch_id) if m.batch_id else None
        out.append(_ledger(ctx, item, v, e.SALE_VOID, -m.delta, batch, reference, ""))
        _alert(ctx, item, v)
        s.variants.save(v)
        ctx.emit(ev.StockMoved(variant=v.id, item=item.id, container=item.container_id, kind=e.SALE_VOID,
                               delta=str(-m.delta), on_hand=str(v.on_hand), reference=reference))
    return out
