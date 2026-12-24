"""Earning: XP awards (once per key), levels from XP, daily streaks, and badges by rule or by hand."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain.errors import Refused, Rejected
from .events import BadgeEarned, LevelledUp
from .ports import now, store


def level_of(xp: int, thresholds: list[int]) -> int:
    """Level 1 from 0 XP; each threshold after the first reaches the next level."""
    level = 1
    for i, need in enumerate(sorted(thresholds)[1:], start=2):
        if xp >= need:
            level = i
    return level


def today(ctx: Context) -> date:
    try:
        zone = ZoneInfo(str(ctx.settings("achievements.timezone")))
    except Exception:  # noqa: BLE001
        zone = ZoneInfo("UTC")
    return datetime.now(zone).date()


def progress(place: UUID, person: UUID, *, create: bool = False) -> e.Progress | None:
    p = store().progress.find(place, person)
    if p is None and create:
        p = e.Progress(id=new_id(), container_id=place, person_id=person)
        store().progress.add(p)
    return p


def award(ctx: Context, person: UUID, xp: int, reason: str, key: str, *, by: UUID | None = None) -> dict[str, Any]:
    """Give XP once for ``key``; also counts ``reason``, keeps the streak, and checks badges."""
    place = ctx.container.id
    reason = str(reason or "").strip()[:60]
    key = str(key or "").strip()[:160]
    if not reason or not key:
        raise Rejected("reason", "required")
    if not isinstance(xp, int) or not -10000 <= xp <= 10000:
        raise Rejected("xp", "out_of_range")
    if store().awards.has(place, person, key):
        return {"awarded": False, **shown(progress(place, person, create=True))}
    store().awards.add(e.Award(id=new_id(), container_id=place, person_id=person, xp=xp, reason=reason, key=key,
                               at=now(), by=by))
    p = progress(place, person, create=True)
    before = p.level
    p.xp = max(0, p.xp + xp)
    p.level = level_of(p.xp, list(ctx.settings("achievements.levels")))
    p.counts = {**p.counts, reason: int(p.counts.get(reason, 0)) + 1}
    day = today(ctx)
    if p.last_day != day:
        p.streak = p.streak + 1 if p.last_day == day - timedelta(days=1) else 1
        p.best_streak = max(p.best_streak, p.streak)
        p.last_day = day
    store().progress.save(p)
    if p.level > before:
        ctx.emit(LevelledUp(person=person, container=place, level=p.level))
    check_badges(ctx, p)
    return {"awarded": True, **shown(p)}


def streak_now(ctx: Context, p: e.Progress) -> int:
    """A streak ends when a whole day passes with nothing done."""
    return p.streak if p.last_day and p.last_day >= today(ctx) - timedelta(days=1) else 0


def check_badges(ctx: Context, p: e.Progress) -> list[e.Badge]:
    got = {x.badge_id for x in store().earned.of(p.container_id, p.person_id)}
    new = []
    for b in store().badges.of(p.container_id):
        if not b.active or b.id in got or b.rule == e.MANUAL:
            continue
        have = {e.XP: p.xp, e.LEVEL: p.level, e.STREAK: p.streak, e.COUNT: int(p.counts.get(b.reason, 0))}[b.rule]
        if have >= b.value:
            _earn(ctx, b, p.person_id, None, "")
            new.append(b)
    return new


def _earn(ctx: Context, b: e.Badge, person: UUID, by: UUID | None, note: str) -> e.Earned:
    x = e.Earned(id=new_id(), container_id=b.container_id, badge_id=b.id, person_id=person, at=now(), by=by,
                 note=note)
    store().earned.add(x)
    ctx.emit(BadgeEarned(badge=b.id, person=person, container=b.container_id, name=b.name))
    return x


def badge(ctx: Context, key: UUID) -> e.Badge:
    b = store().badges.get(key)
    if b is None or b.container_id != ctx.container.id:
        raise Refused("no_such_badge")
    return b


def set_badge(ctx: Context, key: UUID | None, given: dict[str, Any]) -> e.Badge:
    b = (e.Badge(id=new_id(), container_id=ctx.container.id, code="", name="") if key is None
         else badge(ctx, key))
    if key is None or "code" in given:
        code = str(given.get("code") or "").strip().casefold()
        if not code or len(code) > 40 or not all(c.isalnum() or c in "-_" for c in code):
            raise Rejected("code", "invalid_badge_code")
        other = store().badges.by_code(ctx.container.id, code)
        if other is not None and other.id != b.id:
            raise Rejected("code", "badge_code_taken")
        b.code = code
    if key is None or "name" in given:
        b.name = str(given.get("name") or "").strip()[:80]
        if not b.name:
            raise Rejected("name", "required")
    for f, most in (("description", 500), ("icon", 300), ("reason", 60)):
        if f in given:
            setattr(b, f, str(given[f] or "").strip()[:most])
    if "rule" in given:
        if given["rule"] not in e.RULES:
            raise Rejected("rule", "invalid_badge_rule")
        b.rule = given["rule"]
    if "value" in given:
        if not isinstance(given["value"], int) or not 0 <= given["value"] <= 10_000_000:
            raise Rejected("value", "out_of_range")
        b.value = given["value"]
    if "active" in given:
        b.active = bool(given["active"])
    if b.rule != e.MANUAL and b.value < 1:
        raise Rejected("value", "badge_needs_a_value")
    if b.rule == e.COUNT and not b.reason:
        raise Rejected("reason", "badge_needs_a_reason")
    (store().badges.add if key is None else store().badges.save)(b)
    return b


def remove_badge(ctx: Context, key: UUID) -> None:
    b = badge(ctx, key)
    if store().earned.count(b.id):
        raise Refused("badge_earned")
    store().badges.remove(b.id)


def grant(ctx: Context, person: UUID, code: str, note: str) -> e.Earned:
    b = store().badges.by_code(ctx.container.id, str(code or "").strip().casefold())
    if b is None:
        raise Refused("no_such_badge")
    if store().earned.find(b.id, person) is not None:
        raise Refused("badge_already_earned")
    return _earn(ctx, b, person, ctx.actor.id, str(note or "").strip()[:300])


def revoke(ctx: Context, person: UUID, code: str) -> None:
    b = store().badges.by_code(ctx.container.id, str(code or "").strip().casefold())
    x = store().earned.find(b.id, person) if b else None
    if x is None:
        raise Refused("badge_not_earned")
    store().earned.remove(x.id)


def shown(p: e.Progress | None) -> dict[str, Any]:
    if p is None:
        return {"xp": 0, "level": 1, "streak": 0, "best_streak": 0}
    return {"xp": p.xp, "level": p.level, "streak": p.streak, "best_streak": p.best_streak, "last_day": p.last_day}
