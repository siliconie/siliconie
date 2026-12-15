"""Locations and the goods in them: receiving for a client, moving, counting, and letting goods out of bond when
customs clears them. A receipt may carry a handling charge, which the client owes (settlement)."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.customs.interface import api as customs
from siliconie.kernel import Conflict, Invalid, NotFound, new_id
from siliconie.settlement.interface import api as settlement

from ..domain import entities as e
from ..domain import rules
from .ports import LOT, as_uuid, now, refusals, store

HANDLING = "warehouse.handling"


def add_location(place: UUID, given: dict[str, Any]) -> e.Location:
    with refusals():
        found = e.Location(id=new_id(), container_id=place, code=rules.code(given.get("code")),
                           kind=rules.kind(given.get("kind") or "rack"),
                           note=rules.text(given.get("note"), "note", 200))
    if store().locations.by_code(place, found.code):
        raise Conflict(code="location_taken")
    store().locations.add(found)
    return found


def location(place: UUID, location_id: Any) -> e.Location:
    try:
        found = store().locations.get(as_uuid(location_id))
    except (ValueError, TypeError):
        found = None
    if found is None or found.container_id != place or not found.active:
        raise NotFound(code="location_not_found")
    return found


def lot(place: UUID, lot_id: Any, *, locked: bool = False, client: UUID | None = None) -> e.Lot:
    try:
        lid = as_uuid(lot_id)
    except (ValueError, TypeError):
        lid = None
    found = (store().lots.locked(lid) if locked else store().lots.get(lid)) if lid else None
    if found is None or found.container_id != place or (client is not None and found.client_id != client):
        raise NotFound(code="lot_not_found")
    return found


def record(lot_: e.Lot, kind: str, quantity: Decimal, *, source: UUID | None = None, to: UUID | None = None,
           reference: str = "", note: str = "") -> None:
    store().movements.add(e.Movement(id=new_id(), container_id=lot_.container_id, client_id=lot_.client_id,
                                     lot_id=lot_.id, kind=kind, quantity=quantity, from_location=source,
                                     to_location=to, reference=reference, note=note, at=now()))


def receive(place: UUID, given: dict[str, Any]) -> e.Lot:
    """Goods came in for a client. With a customs declaration not yet cleared, they are held in bond."""
    where = location(place, given.get("location"))
    with refusals():
        found = e.Lot(id=new_id(), container_id=place, client_id=as_uuid(given.get("client") or place),
                      sku=rules.code(given.get("sku"), "sku"),
                      description=rules.text(given.get("description"), "description", 300, required=True),
                      location_id=where.id, unit=rules.text(given.get("unit"), "unit", 20),
                      quantity=rules.quantity(given.get("quantity")),
                      reference=rules.text(given.get("reference"), "reference", 60), received_at=now())
        charge = rules.money(given.get("charge"), "charge")
    if given.get("declaration"):
        declared = customs.declaration(given["declaration"])
        if declared is None:
            raise NotFound(code="declaration_not_found")
        if declared["client"] != found.client_id:
            raise Invalid(fields={"declaration": "declaration_not_for_client"})
        found.declaration_id, found.held = declared["id"], declared["status"] != "cleared"
    with refusals():
        rules.check_place(found, where)
    store().lots.add(found)
    record(found, e.RECEIVED, found.quantity, to=where.id, reference=found.reference)
    if charge and found.client_id != place:
        settlement.owe(found.client_id, place, charge, given.get("currency") or "TZS", HANDLING, source_type=LOT,
                       source_id=found.id, memo=f"Receiving {found.sku}")
    return found


def move(place: UUID, lot_id: Any, to: Any, quantity: Any = None) -> e.Lot:
    """Move goods to another location: all that is free, or part of it (which becomes its own lot there)."""
    found = lot(place, lot_id, locked=True)
    where = location(place, to)
    with refusals():
        rules.check_place(found, where)
        amount = rules.quantity(quantity) if quantity not in (None, "") else found.free
    if amount > found.free or amount <= 0:
        raise Conflict(code="not_enough_stock")
    source = found.location_id
    if amount == found.quantity:
        found.location_id = where.id
        store().lots.save(found)
        record(found, e.MOVED, amount, source=source, to=where.id)
        return found
    found.quantity -= amount
    store().lots.save(found)
    part = e.Lot(**{**vars(found), "id": new_id(), "location_id": where.id, "quantity": amount, "reserved": e.ZERO})
    store().lots.add(part)
    record(found, e.MOVED, amount, source=source, to=where.id, note=f"Split to {part.id}")
    record(part, e.MOVED, amount, source=source, to=where.id, note=f"Split from {found.id}")
    return part


def count(place: UUID, lot_id: Any, counted: Any, note: str = "") -> e.Lot:
    """What a count found; never less than is reserved for a release."""
    found = lot(place, lot_id, locked=True)
    with refusals():
        amount = rules.quantity(counted, "counted", zero=True)
        note = rules.text(note, "note", 300)
    if amount < found.reserved:
        raise Conflict(code="not_enough_stock")
    difference = amount - found.quantity
    found.quantity = amount
    store().lots.save(found)
    record(found, e.COUNTED, difference, note=note)
    return found


def cleared(declaration_id: Any) -> int:
    """Customs cleared a declaration: its goods leave bond (they may then move out of the bonded area)."""
    freed = 0
    for found in store().lots.by_declaration(as_uuid(declaration_id)):
        if found.held:
            found.held = False
            store().lots.save(found)
            record(found, e.CLEARED, e.ZERO)
            freed += 1
    return freed
