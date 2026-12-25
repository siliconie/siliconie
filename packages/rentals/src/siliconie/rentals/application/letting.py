"""What a place lets out: its properties and their units."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .ports import now, store


def property_(ctx: Context, key: UUID) -> e.Property:
    p = store().properties.get(key)
    if p is None or p.container_id != ctx.container.id:
        raise Refused("no_such_property")
    return p


def unit(ctx: Context, key: UUID, *, lock: bool = False) -> e.Unit:
    u = store().units.locked(key) if lock else store().units.get(key)
    if u is None or u.container_id != ctx.container.id:
        raise Refused("no_such_unit")
    return u


def set_property(ctx: Context, key: UUID | None, given: dict[str, Any]) -> e.Property:
    p = (e.Property(id=new_id(), container_id=ctx.container.id, name="", created_at=now()) if key is None
         else property_(ctx, key))
    if key is None or "name" in given:
        p.name = rules.text(given.get("name"), "name", 120, needed=True)
    if "kind" in given:
        if given["kind"] not in e.PROPERTY_KINDS:
            raise Rejected("kind", "invalid_property_kind")
        p.kind = given["kind"]
    for name, limit in (("address", 300), ("note", 2000)):
        if name in given:
            setattr(p, name, rules.text(given[name], name, limit))
    if "status" in given:
        if given["status"] not in (e.ACTIVE, e.ARCHIVED):
            raise Rejected("status", "invalid")
        if given["status"] == e.ARCHIVED and any(
                u.status == e.OCCUPIED for u in store().units.of(p.container_id, property=p.id)):
            raise Refused("property_has_tenants")
        p.status = given["status"]
    (store().properties.add if key is None else store().properties.save)(p)
    ctx.changed("rentals.property", resource=p.id)
    return p


def set_unit(ctx: Context, key: UUID | None, given: dict[str, Any]) -> e.Unit:
    if key is None:
        p = property_(ctx, given.get("property") or UUID(int=0))
        u = e.Unit(id=new_id(), container_id=ctx.container.id, property_id=p.id, name="", created_at=now())
    else:
        u = unit(ctx, key, lock=True)
    if key is None or "name" in given:
        u.name = rules.text(given.get("name"), "name", 80, needed=True)
    for name in ("rent", "deposit"):
        if name in given:
            setattr(u, name, rules.money(given[name], name))
    if "bedrooms" in given:
        u.bedrooms = rules.number(given["bedrooms"], "bedrooms", 0, 50)
    if "note" in given:
        u.note = rules.text(given["note"], "note", 2000)
    if "status" in given:
        if given["status"] not in (e.VACANT, e.MAINTENANCE):
            raise Rejected("status", "invalid_unit_status")  # occupied comes from a lease
        if u.status == e.OCCUPIED:
            raise Refused("unit_is_let")
        u.status = given["status"]
    (store().units.add if key is None else store().units.save)(u)
    ctx.changed("rentals.unit", resource=u.id)
    return u
