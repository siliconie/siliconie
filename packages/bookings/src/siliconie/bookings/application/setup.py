"""Setting up: the services a place offers, the resources that deliver them and their hours, and time away."""
from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .ports import as_uuid, now, store


def service(ctx: Context, key: UUID) -> e.Service:
    s = store().services.get(key)
    if s is None or s.container_id != ctx.container.id:
        raise Refused("no_such_service")
    return s


def resource(ctx: Context, key: UUID) -> e.Resource:
    r = store().resources.get(key)
    if r is None or r.container_id != ctx.container.id:
        raise Refused("no_such_resource")
    return r


def set_service(ctx: Context, key: UUID | None, given: dict[str, Any]) -> e.Service:
    s = (e.Service(id=new_id(), container_id=ctx.container.id, name="", created_at=now(),
                   currency=str(ctx.settings("bookings.currency") or "TZS"))
         if key is None else service(ctx, key))
    if key is None or "name" in given:
        s.name = rules.text(given.get("name"), "name", 120, needed=True)
    if "summary" in given:
        s.summary = rules.text(given["summary"], "summary", 2000)
    for name, low, high in (("minutes", 5, 24 * 60 * 14), ("buffer_minutes", 0, 600), ("capacity", 1, 1000),
                            ("lead_minutes", 0, 60 * 24 * 30), ("horizon_days", 1, 730),
                            ("cancel_hours", 0, 24 * 30)):
        if name in given:
            setattr(s, name, rules.number(given[name], name, low, high))
    for name in ("price", "deposit"):
        if name in given:
            setattr(s, name, rules.money(given[name], name))
    if s.deposit > s.price and s.price > 0:
        raise Rejected("deposit", "deposit_above_price")
    if "currency" in given:
        s.currency = rules.text(given["currency"], "currency", 3, needed=True).upper()
    if "needs_approval" in given:
        s.needs_approval = bool(given["needs_approval"])
    if "open_to" in given:
        if given["open_to"] not in (e.MEMBERS, e.ANYONE):
            raise Rejected("open_to", "invalid_open_to")
        s.open_to = given["open_to"]
    if "resources" in given:
        found = []
        for raw in given["resources"] or []:
            r = store().resources.get(as_uuid(raw, "resources") or UUID(int=0))
            if r is None or r.container_id != ctx.container.id:
                raise Rejected("resources", "no_such_resource_here")
            if str(r.id) not in found:
                found.append(str(r.id))
        s.resources = found
    if "status" in given:
        if given["status"] not in (e.ACTIVE, e.ARCHIVED):
            raise Rejected("status", "invalid")
        s.status = given["status"]
    (store().services.add if key is None else store().services.save)(s)
    ctx.changed("bookings.service", resource=s.id)
    return s


def set_resource(ctx: Context, key: UUID | None, given: dict[str, Any]) -> e.Resource:
    r = (e.Resource(id=new_id(), container_id=ctx.container.id, name="", created_at=now(),
                    time_zone=str(ctx.settings("bookings.time_zone") or "Africa/Dar_es_Salaam"))
         if key is None else resource(ctx, key))
    if key is None or "name" in given:
        r.name = rules.text(given.get("name"), "name", 120, needed=True)
    if "kind" in given:
        if given["kind"] not in e.RESOURCE_KINDS:
            raise Rejected("kind", "invalid_resource_kind")
        r.kind = given["kind"]
    if "person" in given:
        who = as_uuid(given["person"], "person")
        if who is not None and not containers.is_member(who, ctx.container.id, through_ancestors=True):
            raise Rejected("person", "not_a_member_of_the_place")
        r.person_id = who
    if "time_zone" in given:
        r.time_zone = rules.zone(given["time_zone"])
    if "hours" in given:
        r.hours = rules.hours(given["hours"])
    if "status" in given:
        if given["status"] not in (e.ACTIVE, e.ARCHIVED):
            raise Rejected("status", "invalid")
        r.status = given["status"]
    (store().resources.add if key is None else store().resources.save)(r)
    ctx.changed("bookings.resource", resource=r.id)
    return r


def block(ctx: Context, key: UUID, starts_at: datetime, ends_at: datetime, reason: str) -> e.Block:
    r = resource(ctx, key)
    if starts_at.tzinfo is None or ends_at.tzinfo is None:
        raise Rejected("starts_at", "needs_time_zone")
    if ends_at <= starts_at:
        raise Rejected("ends_at", "ends_before_it_starts")
    b = e.Block(id=new_id(), container_id=r.container_id, resource_id=r.id, starts_at=starts_at, ends_at=ends_at,
                reason=rules.text(reason, "reason", 200))
    store().blocks.add(b)
    ctx.changed("bookings.resource", resource=r.id)
    return b


def unblock(ctx: Context, key: UUID) -> None:
    b = store().blocks.get(key)
    if b is None or b.container_id != ctx.container.id:
        raise Refused("no_such_block")
    store().blocks.remove(b.id)
    ctx.changed("bookings.resource", resource=b.resource_id)
