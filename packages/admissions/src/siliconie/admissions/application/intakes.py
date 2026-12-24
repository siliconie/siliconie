"""Intakes: rounds a place opens for a stage of a programme, starting in a year or term."""
from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID

from siliconie.academics.interface import api as academics
from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .ports import as_uuid, now, store


def intake(ctx: Context, key: UUID) -> e.Intake:
    found = store().intakes.get(key)
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_intake")
    return found


def _details(ctx: Context, i: e.Intake, given: dict[str, Any]) -> None:
    if "name" in given:
        i.name = rules.text(given["name"], "name", 120, needed=True)
    if "requirements" in given:
        i.requirements = rules.text(given["requirements"], "requirements", 4000)
    for f in ("opens_on", "closes_on"):
        if f in given:
            setattr(i, f, given[f] if isinstance(given[f], date) else None)
    if i.opens_on and i.closes_on and i.closes_on < i.opens_on:
        raise Rejected("closes_on", "intake_closes_before_opening")
    if "seats" in given:
        seats = given["seats"]
        if seats is not None and (not isinstance(seats, int) or not 1 <= seats <= 100000):
            raise Rejected("seats", "out_of_range")
        if seats is not None and seats < store().applications.counted(i.id, e.HOLDING):
            raise Rejected("seats", "seats_below_offers")
        i.seats = seats


def create(ctx: Context, given: dict[str, Any]) -> e.Intake:
    p = academics.programme(as_uuid(given.get("programme"), "programme") or _missing("programme"))
    if p is None or p["container"] != ctx.container.id:
        raise Rejected("programme", "no_such_programme_here")
    stage = given.get("stage") or 1
    if not isinstance(stage, int) or not 1 <= stage <= p["stages"]:
        raise Rejected("stage", "out_of_range")
    period = academics.period(as_uuid(given.get("period"), "period") or _missing("period"))
    if period is None or period["container"] != ctx.container.id:
        raise Rejected("period", "no_such_period_here")
    if period["status"] == "closed":
        raise Rejected("period", "intake_period_closed")
    i = e.Intake(id=new_id(), container_id=ctx.container.id, name="", programme_id=p["id"], stage=stage,
                 period_id=period["id"], created_at=now())
    _details(ctx, i, {"name": given.get("name") or f"{p['name']} {period['name']}", **{
        k: v for k, v in given.items() if k != "name"}})
    store().intakes.add(i)
    return i


def change(ctx: Context, key: UUID, given: dict[str, Any]) -> e.Intake:
    i = intake(ctx, key)
    if i.status == e.CLOSED:
        raise Refused("intake_closed")
    _details(ctx, i, given)
    store().intakes.save(i)
    return i


def move(ctx: Context, key: UUID, status: str) -> e.Intake:
    i = intake(ctx, key)
    if status not in (e.OPEN, e.CLOSED):
        raise Rejected("status", "invalid")
    i.status = status
    store().intakes.save(i)
    return i


def remove(ctx: Context, key: UUID) -> None:
    i = intake(ctx, key)
    if store().applications.counted(i.id):
        raise Refused("intake_has_applications")
    store().intakes.remove(i.id)


def taking(i: e.Intake, today: date) -> bool:
    """Whether it takes applications on a day."""
    return i.status == e.OPEN and (i.opens_on is None or i.opens_on <= today) and (
        i.closes_on is None or today <= i.closes_on)


def _missing(field: str) -> UUID:
    raise Rejected(field, "required")
