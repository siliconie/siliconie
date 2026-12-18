"""Pricing for a place's staff (``manage``): its rate card, and what a service would cost to an address."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import cards
from . import shapes

MANAGE = ["manage"]
KEEP = "pricing.manage"
READ = "pricing.read"
PERMISSIONS = [KEEP, READ]


@dataclass
class Listing:
    service: str = ""


@query("pricing.rate.list", permission=READ, audiences=MANAGE)
def rate_list(ctx: Context, data: Listing) -> list[dict[str, Any]]:
    """The place's rates, by service and name, or those of one service."""
    return [shapes.rate(r) for r in cards.of_place(ctx.container.id, data.service)]


@dataclass
class Create:
    service: str
    name: str
    area: dict[str, Any]
    currency: str = "TZS"
    base: str = "0"
    per_kg: str = "0"
    per_km: str = "0"
    minimum: str = "0"
    free_over: str | None = None
    surcharges: list[dict[str, Any]] = field(default_factory=list)
    eta_days: int | None = None


@command("pricing.rate.create", permission=KEEP, audiences=MANAGE)
def rate_create(ctx: Context, data: Create) -> dict[str, Any]:
    """Add a rate: for a service, in an area (regions and districts, or a centre and radius), with a base, prices
    per kilogram and kilometre, surcharges, a minimum, and an amount above which it is free."""
    given = {k: v for k, v in vars(data).items() if k != "service"}
    return shapes.rate(cards.add(ctx.container.id, data.service, given))


@dataclass
class Change:
    id: UUID
    name: str | None = None
    area: dict[str, Any] | None = None
    currency: str | None = None
    base: str | None = None
    per_kg: str | None = None
    per_km: str | None = None
    minimum: str | None = None
    free_over: str | None = None  # "" for never free
    surcharges: list[dict[str, Any]] | None = None
    eta_days: int | None = None
    active: bool | None = None


@command("pricing.rate.update", permission=KEEP, audiences=MANAGE)
def rate_update(ctx: Context, data: Change) -> dict[str, Any]:
    given = {k: v for k, v in vars(data).items() if k != "id" and v is not None}
    return shapes.rate(cards.change(data.id, given, ctx.container.id))


@dataclass
class ById:
    id: UUID


@command("pricing.rate.remove", permission=KEEP, audiences=MANAGE)
def rate_remove(ctx: Context, data: ById) -> dict[str, Any]:
    cards.remove(data.id, ctx.container.id)
    return {"removed": True}


@dataclass
class Ask:
    service: str
    to: dict[str, Any]
    weight_grams: int = 0
    value: str = "0"
    currency: str = ""
    distance_km: float | None = None
    extras: list[str] = field(default_factory=list)  # optional surcharges wanted, by label


@query("pricing.quote", permission=READ, audiences=MANAGE)
def quote(ctx: Context, data: Ask) -> dict[str, Any]:
    """What the place's rate card charges for a service to an address; ``found`` false when no rate covers it."""
    found = cards.quote(ctx.container.id, data.service, data.to, weight_grams=max(data.weight_grams, 0),
                        value=Decimal(str(data.value or 0)), currency=data.currency, distance_km=data.distance_km,
                        extras=data.extras)
    return {"found": False} if found is None else {"found": True, **shapes.quote(found)}


OPERATIONS = [rate_list, rate_create, rate_update, rate_remove, quote]
