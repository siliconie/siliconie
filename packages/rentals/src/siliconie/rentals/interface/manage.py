"""Rentals, for the people who run a place (``manage``): properties and units, leases, rent and extra charges, and
ending a lease with its deposit."""
from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import leasing, letting
from ..application.ports import refusals, store
from ..domain import entities as e
from . import shapes

MANAGE = ["manage"]
READ, WRITE, LEASE = "rentals.read", "rentals.manage", "rentals.lease"
PERMISSIONS = [READ, WRITE, LEASE]


def given_of(data: Any) -> dict[str, Any]:
    return {f.name: v for f in fields(data) if f.name != "id" and (v := getattr(data, f.name)) is not None}


@dataclass
class Nothing:
    pass


@query("rentals.property.list", permission=READ, audiences=MANAGE)
def property_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"items": [shapes.property_(p) for p in store().properties.of(ctx.container.id)]}


@dataclass
class PropertySet:
    id: UUID | None = None  # none: a new property
    name: str | None = None
    kind: str | None = None  # apartments, house, commercial, hostel, land or other
    address: str | None = None
    note: str | None = None
    status: str | None = None  # active or archived


@command("rentals.property.set", permission=WRITE, audiences=MANAGE)
def property_set(ctx: Context, data: PropertySet) -> dict[str, Any]:
    with refusals():
        return shapes.property_(letting.set_property(ctx, data.id, given_of(data)))


@dataclass
class Units:
    property: UUID | None = None
    status: str = ""


@query("rentals.unit.list", permission=READ, audiences=MANAGE)
def unit_list(ctx: Context, data: Units) -> dict[str, Any]:
    return {"items": [shapes.unit(u) for u in
                      store().units.of(ctx.container.id, property=data.property, status=data.status)]}


@dataclass
class UnitSet:
    id: UUID | None = None  # none: a new unit of ``property``
    property: UUID | None = None
    name: str | None = None
    rent: str | None = None
    deposit: str | None = None
    bedrooms: int | None = None
    note: str | None = None
    status: str | None = None  # vacant or maintenance


@command("rentals.unit.set", permission=WRITE, audiences=MANAGE)
def unit_set(ctx: Context, data: UnitSet) -> dict[str, Any]:
    with refusals():
        return shapes.unit(letting.set_unit(ctx, data.id, given_of(data)))


@dataclass
class Leases:
    status: str = ""
    unit: UUID | None = None


@query("rentals.lease.list", permission=READ, audiences=MANAGE)
def lease_list(ctx: Context, data: Leases) -> dict[str, Any]:
    return {"items": [shapes.lease(x) for x in
                      store().leases.of(ctx.container.id, status=data.status, unit=data.unit)]}


@dataclass
class One:
    id: UUID


@query("rentals.lease.show", permission=READ, audiences=MANAGE)
def lease_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.lease(leasing.lease(ctx, data.id), full=True)


@dataclass
class Start:
    unit: UUID
    starts_on: date
    ends_on: date | None = None
    rent: str | None = None  # none: the unit's
    deposit: str | None = None  # none: the unit's
    due_day: int | None = None  # none: the day it starts, at most 28
    currency: str | None = None
    tenant: UUID | None = None  # someone with an account; or give a name
    tenant_name: str | None = None
    tenant_phone: str | None = None
    tenant_email: str | None = None


@command("rentals.lease.start", permission=LEASE, audiences=MANAGE)
def lease_start(ctx: Context, data: Start) -> dict[str, Any]:
    """Let a vacant unit. The deposit and the first month's rent are billed now; each later month is billed a few
    days before it is due."""
    with refusals():
        return shapes.lease(leasing.start(ctx, data.unit, given_of(data)), full=True)


@dataclass
class Extra:
    lease: UUID
    amount: str
    description: str
    kind: str = "other"  # utility or other
    due_on: date | None = None


@command("rentals.charge.add", permission=LEASE, audiences=MANAGE)
def charge_add(ctx: Context, data: Extra) -> dict[str, Any]:
    with refusals():
        return shapes.charge(leasing.charge(ctx, data.lease, given_of(data)))


@dataclass
class Void:
    id: UUID
    reason: str


@command("rentals.charge.void", permission=LEASE, audiences=MANAGE)
def charge_void(ctx: Context, data: Void) -> dict[str, Any]:
    with refusals():
        return shapes.charge(leasing.void(ctx, data.id, data.reason))


@dataclass
class Month:
    period: str  # such as 2026-12


@command("rentals.rent.bill_month", permission=LEASE, audiences=MANAGE)
def bill_month(ctx: Context, data: Month) -> dict[str, Any]:
    """Bill a month's rent now for every active lease that has none for it yet."""
    with refusals():
        return {"billed": leasing.bill_month(ctx, data.period)}


@dataclass
class Charges:
    period: str = ""
    status: str = ""  # billed, paid or void


@query("rentals.charge.list", permission=READ, audiences=MANAGE)
def charge_list(ctx: Context, data: Charges) -> dict[str, Any]:
    return {"items": [shapes.charge(c) for c in
                      store().charges.of_place(ctx.container.id, period=data.period, status=data.status)]}


@query("rentals.overview", permission=READ, audiences=MANAGE)
def overview(ctx: Context, data: Nothing) -> dict[str, Any]:
    """Units let and vacant, and what active leases owe."""
    units = store().units.of(ctx.container.id)
    owing = []
    for x in store().leases.of(ctx.container.id, status=e.ACTIVE):
        b = leasing.balance(x)
        if b["owed"] > 0:
            owing.append({**shapes.lease(x)})
    return {"units": len(units), "let": sum(1 for u in units if u.status == e.OCCUPIED),
            "vacant": sum(1 for u in units if u.status == e.VACANT),
            "maintenance": sum(1 for u in units if u.status == e.MAINTENANCE),
            "owed": sum((x["owed"] for x in owing), 0), "owing": owing}


@dataclass
class End:
    id: UUID
    ended_on: date | None = None  # none: today
    keep: str | None = None  # what of the deposit the place keeps
    note: str | None = None


@command("rentals.lease.end", permission=LEASE, audiences=MANAGE)
def lease_end(ctx: Context, data: End) -> dict[str, Any]:
    """End a lease: later unpaid rent is called off, the unit is free, and the deposit goes back less what is kept."""
    with refusals():
        return shapes.lease(leasing.end(ctx, data.id, given_of(data)), full=True)


OPERATIONS = [property_list, property_set, unit_list, unit_set, lease_list, lease_show, lease_start, charge_add,
              charge_void, bill_month, charge_list, overview, lease_end]
