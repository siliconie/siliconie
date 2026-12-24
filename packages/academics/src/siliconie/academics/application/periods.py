"""Years and terms: a term lies inside its year, terms of a year never overlap, and nor do years."""
from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import PeriodChanged
from .ports import as_uuid, now, store, used


def period(ctx: Context, key: UUID) -> e.Period:
    found = store().periods.get(key)
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_period")
    return found


def _fits(ctx: Context, p: e.Period) -> None:
    rules.span(p.start_on, p.end_on)
    if p.kind == e.TERM:
        year = store().periods.get(p.parent_id) if p.parent_id else None
        if year is None or year.container_id != ctx.container.id or year.kind != e.YEAR:
            raise Rejected("year", "no_such_year")
        if p.start_on < year.start_on or p.end_on > year.end_on:
            raise Rejected("start_on", "term_outside_year")
        others = store().periods.of(ctx.container.id, kind=e.TERM, parent=year.id)
    else:
        if store().periods.of(ctx.container.id, kind=e.TERM, parent=p.id) and any(
                t.start_on < p.start_on or t.end_on > p.end_on
                for t in store().periods.of(ctx.container.id, kind=e.TERM, parent=p.id)):
            raise Rejected("start_on", "year_leaves_out_terms")
        others = store().periods.of(ctx.container.id, kind=e.YEAR)
    for o in others:
        if o.id != p.id and rules.overlaps(p.start_on, p.end_on, o.start_on, o.end_on):
            raise Rejected("start_on", "periods_overlap")
    for o in store().periods.of(ctx.container.id, kind=p.kind):
        if o.id != p.id and o.parent_id == p.parent_id and o.name.casefold() == p.name.casefold():
            raise Rejected("name", "period_name_taken")


def create(ctx: Context, given: dict[str, Any]) -> e.Period:
    kind = given.get("kind") or e.YEAR
    if kind not in e.KINDS:
        raise Rejected("kind", "invalid_period_kind")
    if not isinstance(given.get("start_on"), date):
        raise Rejected("start_on", "required")
    if not isinstance(given.get("end_on"), date):
        raise Rejected("end_on", "required")
    p = e.Period(id=new_id(), container_id=ctx.container.id, name=rules.text(given.get("name"), "name", 60,
                 needed=True), kind=kind, start_on=given["start_on"], end_on=given["end_on"],
                 parent_id=as_uuid(given.get("year"), "year") if kind == e.TERM else None, created_at=now())
    _fits(ctx, p)
    store().periods.add(p)
    return p


def change(ctx: Context, key: UUID, given: dict[str, Any]) -> e.Period:
    p = period(ctx, key)
    if p.status == e.CLOSED:
        raise Refused("period_closed")
    if "name" in given:
        p.name = rules.text(given["name"], "name", 60, needed=True)
    for f in ("start_on", "end_on"):
        if isinstance(given.get(f), date):
            setattr(p, f, given[f])
    _fits(ctx, p)
    store().periods.save(p)
    return p


def move(ctx: Context, key: UUID, status: str) -> e.Period:
    """Open a planned or closed year or term, or close an open one. A term opens only in an open year, and a year
    closes only once its terms have."""
    p = period(ctx, key)
    if status == p.status:
        return p
    if status == e.OPEN:
        if p.kind == e.TERM:
            year = store().periods.get(p.parent_id)
            if year is None or year.status != e.OPEN:
                raise Refused("year_not_open")
    elif status == e.CLOSED:
        if p.status != e.OPEN:
            raise Refused("period_not_open")
        if p.kind == e.YEAR and any(t.status == e.OPEN for t in store().periods.of(
                ctx.container.id, kind=e.TERM, parent=p.id)):
            raise Refused("terms_still_open")
    else:
        raise Rejected("status", "invalid_period_status")
    p.status = status
    store().periods.save(p)
    ctx.emit(PeriodChanged(period=p.id, container=p.container_id, status=status))
    return p


def remove(ctx: Context, key: UUID) -> None:
    p = period(ctx, key)
    if p.status != e.PLANNED:
        raise Refused("period_in_use")
    if store().periods.of(ctx.container.id, kind=e.TERM, parent=p.id) or store().classes.counted(period=p.id) \
            or used("period", p.id):
        raise Refused("period_in_use")
    store().periods.remove(p.id)


def current(place: UUID, on: date) -> dict[str, e.Period | None]:
    """The open year and term that hold a day."""
    out: dict[str, e.Period | None] = {"year": None, "term": None}
    for kind in e.KINDS:
        for p in store().periods.of(place, kind=kind):
            if p.status == e.OPEN and p.start_on <= on <= p.end_on:
                out[kind] = p
                break
    return out
