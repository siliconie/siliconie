"""A place as a carrier: its profile, the zones it serves at what rates, its drivers and vehicles. And which
carrier a shop's deliveries go to, and what they cost."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from siliconie.kernel import Conflict, Context, Invalid, NotFound
from siliconie.kernel.isolation import system_context

from siliconie.geo.interface import api as geo

from ..domain import entities as e
from ..domain import rules
from .ports import as_uuid, entitled, now, refusals, require_entitled, store


# The profile.

def profile(container_id: UUID) -> e.Carrier | None:
    return store().carriers.get(container_id)


def update(ctx: Context, given: dict[str, Any]) -> e.Carrier:
    require_entitled(ctx)
    from siliconie.container.interface import api as containers

    s = store()
    found = s.carriers.get(ctx.container.id)
    if found is None:
        place = containers.containers_of([ctx.container.id]).get(ctx.container.id)
        found = e.Carrier(container_id=ctx.container.id,
                          name=(place.display_name or place.name) if place else "", modes=["motorcycle"])
    with refusals():
        if "name" in given:
            found.name = rules.text(given["name"], "name", 120, required=True)
        if "modes" in given:
            found.modes = rules.modes(given["modes"])
        if "description" in given:
            found.description = rules.text(given["description"], "description", 1000)
        if "phone" in given:
            found.phone = rules.text(given["phone"], "phone", 30)
    for flag in ("public", "active"):
        if flag in given:
            setattr(found, flag, bool(given[flag]))
    found.updated_at = now()
    s.carriers.save(found)
    return found


# Zones.

def _zone_fields(z: e.Zone, given: dict[str, Any]) -> None:
    with refusals():
        if "name" in given:
            z.name = rules.text(given["name"], "name", 120, required=True)
        if "regions" in given:
            z.regions = rules.names(given["regions"], "regions")
        if "districts" in given:
            z.districts = rules.names(given["districts"], "districts")
        if "currency" in given:
            z.currency = rules.text(given["currency"], "currency", 3, required=True).upper()
        for k in ("fee", "per_kg"):
            if k in given:
                setattr(z, k, rules.money(given[k], k))
        if "free_over" in given:
            z.free_over = rules.money(given["free_over"], "free_over", optional=True)
    if "eta_days" in given:
        value = given["eta_days"]
        if value not in (None, "") and (isinstance(value, bool) or not isinstance(value, int) or
                                        not 0 <= value <= 90):
            raise Invalid(fields={"eta_days": "invalid"})
        z.eta_days = None if value in (None, "") else value
    if "active" in given:
        z.active = bool(given["active"])
    if not z.regions:
        raise Invalid(fields={"regions": "required"})


def add_zone(ctx: Context, given: dict[str, Any]) -> e.Zone:
    require_entitled(ctx)
    z = e.Zone(id=uuid4(), container_id=ctx.container.id, name="", regions=[])
    _zone_fields(z, {"name": "", **given})
    store().zones.add(z)
    return z


def find_zone(ctx: Context, zone_id: Any) -> e.Zone:
    try:
        found = store().zones.get(as_uuid(zone_id))
    except ValueError:
        found = None
    if found is None or found.container_id != ctx.container.id:
        raise NotFound(code="zone_not_found")
    return found


def change_zone(ctx: Context, zone_id: Any, given: dict[str, Any]) -> e.Zone:
    z = find_zone(ctx, zone_id)
    _zone_fields(z, given)
    store().zones.save(z)
    return z


def remove_zone(ctx: Context, zone_id: Any) -> None:
    store().zones.delete(find_zone(ctx, zone_id).id)


# Drivers and vehicles.

def add_driver(ctx: Context, person: Any, name: str = "", phone: str = "", mode: str = "motorcycle") -> e.Driver:
    """Make a member of the place one of its drivers: they see and move the shipments given to them."""
    require_entitled(ctx)
    from siliconie.container.interface import api as containers
    from siliconie.identity.interface import api as identity

    person = as_uuid(person)
    if person not in set(containers.member_ids(ctx.container.id)):
        raise Conflict(code="driver_not_a_member")
    if any(d.person == person and d.active for d in store().drivers.of(ctx.container.id)):
        raise Conflict(code="already_a_driver")
    who = identity.actor(person)
    with refusals():
        d = e.Driver(id=uuid4(), container_id=ctx.container.id, person=person,
                     name=rules.text(name or (who.display_name if who else ""), "name", 120, required=True),
                     phone=rules.text(phone, "phone", 30), mode=rules.mode(mode), created_at=now())
    store().drivers.add(d)
    return d


def find_driver(ctx: Context, driver_id: Any) -> e.Driver:
    try:
        found = store().drivers.get(as_uuid(driver_id))
    except ValueError:
        found = None
    if found is None or found.container_id != ctx.container.id:
        raise NotFound(code="driver_not_found")
    return found


def change_driver(ctx: Context, driver_id: Any, given: dict[str, Any]) -> e.Driver:
    d = find_driver(ctx, driver_id)
    with refusals():
        if "name" in given:
            d.name = rules.text(given["name"], "name", 120, required=True)
        if "phone" in given:
            d.phone = rules.text(given["phone"], "phone", 30)
        if "mode" in given:
            d.mode = rules.mode(given["mode"])
    if "active" in given:
        d.active = bool(given["active"])
    store().drivers.save(d)
    return d


def add_vehicle(ctx: Context, given: dict[str, Any]) -> e.Vehicle:
    require_entitled(ctx)
    with refusals():
        v = e.Vehicle(id=uuid4(), container_id=ctx.container.id, mode=rules.mode(given.get("mode")),
                      plate=rules.text(given.get("plate"), "plate", 20),
                      capacity_kg=rules.money(given.get("capacity_kg"), "capacity_kg", optional=True))
    store().vehicles.add(v)
    return v


def change_vehicle(ctx: Context, vehicle_id: Any, given: dict[str, Any]) -> e.Vehicle:
    try:
        v = store().vehicles.get(as_uuid(vehicle_id))
    except ValueError:
        v = None
    if v is None or v.container_id != ctx.container.id:
        raise NotFound(code="vehicle_not_found")
    with refusals():
        if "mode" in given:
            v.mode = rules.mode(given["mode"])
        if "plate" in given:
            v.plate = rules.text(given["plate"], "plate", 20)
        if "capacity_kg" in given:
            v.capacity_kg = rules.money(given["capacity_kg"], "capacity_kg", optional=True)
    if "active" in given:
        v.active = bool(given["active"])
    store().vehicles.save(v)
    return v


# Which carrier, and at what cost.

def _usable(carrier_id: UUID, *, own: bool = False) -> bool:
    """Active and licensed. A shop delivering itself needs no profile; one it has must be active."""
    found = store().carriers.get(carrier_id)
    if (found is None and not own) or (found is not None and not found.active):
        return False
    with system_context(carrier_id) as there:
        return entitled(there)


def carrier_for(place: UUID) -> UUID | None:
    """Who carries a shop's deliveries: the carrier it chose (``logistics.carrier``), if that carrier is listed
    and active; otherwise the shop itself, if it has zones of its own; otherwise nobody."""
    with system_context(place) as there:
        chosen = str(there.settings("logistics.carrier") or "").strip()
    if chosen:
        try:
            cid = as_uuid(chosen)
        except ValueError:
            cid = None
        found = store().carriers.get(cid) if cid else None
        if found is not None and found.public and _usable(cid):
            return cid
    if any(z.active for z in store().zones.of(place)) and _usable(place, own=True):
        return place
    return None


def zone_for(zones: list[e.Zone], to: dict[str, Any]) -> e.Zone | None:
    """The zone serving an address: the closest fit (one naming its district before one covering its whole
    region), and the cheapest of those."""
    fits = [(geo.covers({"regions": z.regions, "districts": z.districts}, to), z) for z in zones
            if z.active and z.regions]
    best = max((fit for fit, _ in fits), default=geo.NONE)
    found = [z for fit, z in fits if fit == best and best != geo.NONE]
    return min(found, key=lambda z: z.fee) if found else None


def quote(place: UUID, to: dict[str, Any], weight_grams: int, value: Decimal,
          currency: str) -> dict[str, Any] | None:
    """What delivering from a shop to an address costs, through its carrier: None where nobody delivers."""
    carrier = carrier_for(place)
    if carrier is None:
        return None
    zones = [z for z in store().zones.of(carrier) if not currency or z.currency == currency]
    zone = zone_for(zones, to)
    if zone is None:
        return None
    return {"fee": rules.cost(zone, weight_grams, value), "eta_days": zone.eta_days, "carrier": carrier,
            "zone": zone.id, "currency": zone.currency}
