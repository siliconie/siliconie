"""Releases: a client asks for its goods to go out; they are reserved until the warehouse dispatches them (maybe
with a charge the client owes) or the client cancels."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.geo.interface import api as geo
from siliconie.kernel import Conflict, Context, Invalid, NotFound, new_id
from siliconie.settlement.interface import api as settlement

from ..domain import entities as e
from ..domain import rules
from . import stock
from .ports import RELEASE, as_uuid, now, refusals, store

DISPATCH = "warehouse.dispatch"


def get(release_id: Any) -> e.Release:
    try:
        found = store().releases.get(as_uuid(release_id))
    except (ValueError, TypeError):
        found = None
    if found is None:
        raise NotFound(code="release_not_found")
    return found


def _locked(release_id: Any, *, warehouse: UUID | None = None, client: UUID | None = None) -> e.Release:
    found = get(release_id)
    if (warehouse and found.container_id != warehouse) or (client and found.client_id != client):
        raise NotFound(code="release_not_found")
    return store().releases.locked(found.id)


def request(ctx: Context, warehouse: Any, given: dict[str, Any]) -> e.Release:
    """The client place asks for goods to go out of a warehouse."""
    client = ctx.container.id
    place = as_uuid(warehouse)
    lines = given.get("lines")
    if not isinstance(lines, list) or not lines or len(lines) > 100:
        raise Invalid(fields={"lines": "required"})
    taken = []
    for x in lines:
        if not isinstance(x, dict):
            raise Invalid(fields={"lines": "invalid"})
        found = stock.lot(place, x.get("lot"), locked=True, client=client)
        with refusals():
            amount = rules.quantity(x.get("quantity"), "lines.quantity")
        if found.held:
            raise Conflict(code="lot_in_bond")
        if amount > found.free:
            raise Conflict(code="not_enough_stock")
        found.reserved += amount
        store().lots.save(found)
        taken.append({"lot": str(found.id), "sku": found.sku, "quantity": str(amount)})
    with refusals():
        r = e.Release(id=new_id(), container_id=place, client_id=client, lines=taken,
                      deliver_to=geo.address(given.get("deliver_to"), "deliver_to", required=False),
                      reference=rules.text(given.get("reference"), "reference", 60),
                      note=rules.text(given.get("note"), "note", 500), created_at=now())
    store().releases.add(r)
    return r


def _unreserve(r: e.Release) -> None:
    for x in r.lines:
        found = store().lots.locked(as_uuid(x["lot"]))
        if found is not None:
            found.reserved = max(found.reserved - Decimal(x["quantity"]), e.ZERO)
            store().lots.save(found)


def cancel(ctx: Context, release_id: Any) -> e.Release:
    r = _locked(release_id, client=ctx.container.id)
    if r.status != e.REQUESTED:
        raise Conflict(code="release_closed")
    _unreserve(r)
    r.status = e.CANCELLED
    store().releases.save(r)
    return r


def dispatch(ctx: Context, release_id: Any, charge: Any = 0, currency: str = "TZS") -> e.Release:
    """The goods went out: they leave the lots, and the client owes the charge."""
    r = _locked(release_id, warehouse=ctx.container.id)
    if r.status != e.REQUESTED:
        raise Conflict(code="release_closed")
    with refusals():
        r.charge = rules.money(charge, "charge")
    for x in r.lines:
        found = store().lots.locked(as_uuid(x["lot"]))
        amount = Decimal(x["quantity"])
        found.quantity -= amount
        found.reserved = max(found.reserved - amount, e.ZERO)
        store().lots.save(found)
        stock.record(found, e.RELEASED, -amount, source=found.location_id, reference=r.reference)
    r.status, r.dispatched_at = e.DISPATCHED, now()
    store().releases.save(r)
    if r.charge and r.client_id != r.container_id:
        settlement.owe(r.client_id, r.container_id, r.charge, currency or "TZS", DISPATCH, source_type=RELEASE,
                       source_id=r.id, memo=f"Releasing {r.reference or r.id}")
    return r


def listed(place: UUID, side: str, status: str, after: UUID | None, limit: int) -> list[e.Release]:
    if status and status not in (e.REQUESTED, e.DISPATCHED, e.CANCELLED):
        raise Invalid(fields={"status": "invalid"})
    if side == "client":
        return store().releases.of_client(place, status, after, limit)
    return store().releases.of_warehouse(place, status, after, limit)
