"""Milestones, recorded by the package that owns a thing, and positions, reported by whoever its package allows
while it is moving. Positions come at most every few seconds and are kept for ``tracking.position.keep``."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from uuid import uuid4

from siliconie.geo.interface import api as geo
from siliconie.kernel import Conflict, Context, NotFound

from ..domain import entities as e
from ..domain import rules
from . import events as ev
from .ports import now, refusals, store, subject_of


def _by(ctx: Context) -> Any:
    return None if ctx.actor.system or ctx.actor.anonymous else ctx.actor.id


def _place(subject_type: str, subject_id: Any) -> tuple[Any, str]:
    sid = str(subject_id or "")[:64]
    place = subject_of(subject_type).place(sid) if sid else None
    if place is None:
        raise NotFound(code="tracking_subject_not_found")
    return place, sid


def record(ctx: Context, subject_type: str, subject_id: Any, code: str, *, note: str = "", lat: Any = None,
           lng: Any = None, at: datetime | None = None) -> e.Milestone:
    """Its package says a thing reached a step. Kept as it is, never changed."""
    place, sid = _place(subject_type, subject_id)
    with refusals():
        item = e.Milestone(id=uuid4(), subject_type=subject_type, subject_id=sid, container_id=place,
                           code=rules.code(code), note=rules.note(note), by=_by(ctx), at=at or now())
    where = geo.point(lat, lng)
    if where is not None:
        item.lat, item.lng = where
    store().milestones.add(item)
    ctx.emit(ev.MilestoneRecorded(subject_type=subject_type, subject_id=sid, place=place, code=item.code))
    return item


def following(ctx: Context, subject_type: str, subject_id: Any) -> str:
    """The subject's id, when the person may follow it; otherwise it does not exist for them."""
    subject = subject_of(subject_type)
    _, sid = _place(subject_type, subject_id)
    if not ctx.actor.system and not subject.can_follow(ctx, sid):
        raise NotFound(code="tracking_subject_not_found")
    return sid


def report(ctx: Context, subject_type: str, subject_id: Any, lat: Any, lng: Any,
           accuracy_m: Any = None) -> e.Position:
    """Someone allowed says where a moving thing is. Reports closer together than a few seconds are not kept:
    the last kept position is the answer."""
    subject = subject_of(subject_type)
    place, sid = _place(subject_type, subject_id)
    if not subject.can_report(ctx, sid):
        raise NotFound(code="tracking_subject_not_found")
    if not subject.live(sid):
        raise Conflict(code="tracking_not_live")
    where = geo.point(lat, lng)
    if where is None:
        geo.point(lat, None)  # names the missing half
    with refusals():
        accuracy = rules.accuracy(accuracy_m)
    at = now()
    s = store()
    last = s.positions.latest(subject_type, sid)
    if last is not None and not rules.worth_keeping(last.at, at):
        return last
    item = e.Position(id=uuid4(), subject_type=subject_type, subject_id=sid, container_id=place, lat=where[0],
                      lng=where[1], by=_by(ctx), accuracy_m=accuracy, at=at)
    s.positions.add(item)
    keep = int(ctx.settings("tracking.position.keep") or 0)
    if keep:
        s.positions.prune(subject_type, sid, at - timedelta(seconds=keep))
    return item


def history(subject_type: str, subject_id: str) -> list[e.Milestone]:
    return store().milestones.of(subject_type, subject_id)


def latest(subject_type: str, subject_id: str) -> e.Position | None:
    return store().positions.latest(subject_type, subject_id)


def trail(subject_type: str, subject_id: str, limit: int = rules.MAX_TRAIL) -> list[e.Position]:
    return store().positions.trail(subject_type, subject_id, max(1, min(limit, rules.MAX_TRAIL)))
