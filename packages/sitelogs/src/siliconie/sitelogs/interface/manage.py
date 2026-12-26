"""Site logs (``manage``): sites, each day's log written and signed, countersigned by a supervisor, and a summary
of a period."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import logging
from ..application.ports import about_site, refusals, store
from ..domain import entities as e
from . import shapes

MANAGE = ["manage"]
READ, WRITE, REVIEW, SETUP = "sitelogs.read", "sitelogs.write", "sitelogs.review", "sitelogs.setup"
PERMISSIONS = [READ, WRITE, REVIEW, SETUP]


@dataclass
class SiteSet:
    id: UUID | None = None
    name: str | None = None
    code: str | None = None
    address: str | None = None
    project: UUID | None = None
    manager: UUID | None = None
    active: bool | None = None


@command("sitelogs.site.set", permission=SETUP, audiences=MANAGE)
def site_set(ctx: Context, data: SiteSet) -> dict[str, Any]:
    with refusals():
        given = {k: getattr(data, k) for k in ("name", "code", "address", "project", "manager", "active")
                 if getattr(data, k) is not None}
        return shapes.site(logging.set_site(ctx, data.id, given))


@dataclass
class Nothing:
    pass


@query("sitelogs.site.list", permission=READ, audiences=MANAGE)
def site_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"items": [shapes.site(s) for s in store().sites.of(ctx.container.id)]}


@dataclass
class Write:
    site: UUID
    day: date | None = None  # none: today, where the place is
    weather: dict | None = None  # {"morning": "sunny", "afternoon": "rain", "rain_mm": 12, "temperature": 29}
    workforce: list[dict] | None = None  # [{"trade": "masons", "count": 12, "company": ""}]
    equipment: list[dict] | None = None  # [{"name": "Excavator", "hours": 6, "idle_hours": 2}]
    work: list[str] | None = None
    deliveries: list[dict] | None = None  # [{"item", "quantity", "supplier", "note"}]
    visitors: list[dict] | None = None  # [{"name", "organisation", "purpose"}]
    delays: list[dict] | None = None  # [{"cause": weather|materials|..., "hours", "note"}]
    notes: str | None = None
    photos: list[str] | None = None  # storage file ids


@command("sitelogs.log.write", permission=WRITE, audiences=MANAGE)
def log_write(ctx: Context, data: Write) -> dict[str, Any]:
    """Start the day's log or change it while it is a draft; parts left out stay as they are."""
    with refusals():
        given = {k: getattr(data, k) for k in e.PARTS if getattr(data, k) is not None}
        return shapes.log(logging.write(ctx, data.site, data.day, given))


@dataclass
class One:
    id: UUID


@command("sitelogs.log.sign", permission=WRITE, audiences=MANAGE)
def log_sign(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.log(logging.sign(ctx, data.id))


@command("sitelogs.log.countersign", permission=REVIEW, audiences=MANAGE)
def log_countersign(ctx: Context, data: One) -> dict[str, Any]:
    """Check and countersign someone else's signed log; after that it never changes."""
    with refusals():
        return shapes.log(logging.countersign(ctx, data.id))


@dataclass
class Back:
    id: UUID
    reason: str


@command("sitelogs.log.send_back", permission=REVIEW, audiences=MANAGE)
def log_send_back(ctx: Context, data: Back) -> dict[str, Any]:
    with refusals():
        return shapes.log(logging.send_back(ctx, data.id, data.reason))


@dataclass
class Remark:
    id: UUID
    text: str


@command("sitelogs.log.remark", permission=WRITE, audiences=MANAGE)
def log_remark(ctx: Context, data: Remark) -> dict[str, Any]:
    """Add to a signed log; what it says stays."""
    with refusals():
        return shapes.log(logging.remark(ctx, data.id, data.text))


@query("sitelogs.log.show", permission=READ, audiences=MANAGE)
def log_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.log(logging.get(ctx, data.id))


@dataclass
class Period:
    site: UUID
    first: date | None = None  # none: 30 days before last
    last: date | None = None  # none: today


@query("sitelogs.log.list", permission=READ, audiences=MANAGE)
def log_list(ctx: Context, data: Period) -> dict[str, Any]:
    with refusals():
        s, logs, start, end = logging.between(ctx, data.site, data.first, data.last)
        return {"site": shapes.site(s), "items": [shapes.log(x) for x in logs],
                "summary": logging.summary(logs, start, end), "about": about_site(ctx, s.id, start, end)}


@query("sitelogs.waiting", permission=REVIEW, audiences=MANAGE)
def log_waiting(ctx: Context, data: Nothing) -> dict[str, Any]:
    """Signed logs waiting to be countersigned, oldest day first."""
    return {"items": [shapes.log(x) for x in logging.waiting(ctx)]}


OPERATIONS = [site_set, site_list, log_write, log_sign, log_countersign, log_send_back, log_remark, log_show,
              log_list, log_waiting]
