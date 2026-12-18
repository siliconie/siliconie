"""Collecting: a browser's batch of events, and what the server records from packages' own events."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Rejected
from . import people
from .ports import now, store


def _lowest(*levels: str) -> str:
    return min(levels, key=e.CONSENTS.index)


def _member(person: UUID, place: UUID) -> bool:
    from siliconie.container.interface import api as containers

    try:
        return containers.is_member(person, place, through_ancestors=True)
    except Exception:
        return False


def _session(s: Any, visitor: UUID, key: str, asked: UUID | None, at: datetime, ua: str, locale: str,
             bot: bool) -> e.Session:
    found = s.sessions.get(asked) if asked else None
    if found is not None and found.visitor == visitor and at - found.last_seen_at <= rules.SESSION_IDLE:
        if key and not found.key:
            found.key = key
        return found
    device = rules.device_of(ua)
    item = e.Session(id=new_id(), visitor=visitor, key=key, started_at=at, last_seen_at=at, language=locale[:8],
                     bot=bot, **device)
    s.sessions.add(item)
    return item


def collect(ctx: Context, *, batch: UUID | None, visitor: UUID | None, consent: str, dnt: bool,
            session: UUID | None, events: list[dict[str, Any]]) -> dict[str, Any]:
    """Keep a browser's events, as much as the person allows. Events it may not send are dropped and counted."""
    if len(events) > rules.MAX_BATCH:
        raise Rejected("events", "too_many_events")
    rules.check_consent(consent)
    at, s = now(), store()
    person = None if (ctx.actor.anonymous or ctx.actor.system) else ctx.actor.id
    level = e.ESSENTIAL if dnt else consent
    if person is not None:
        level = _lowest(level, people.level_of(person, ctx))
    if batch is not None and not s.batches.first_time(batch, at):
        return {"accepted": 0, "rejected": 0, "duplicate": True, "session": str(session) if session else None,
                "consent": level}
    keeps_history = rules.allows(level, e.ANALYTICS) and visitor is not None
    key = people.key_of(person, ctx) if (person is not None and keeps_history) else ""
    bot = rules.is_bot(ctx.user_agent)
    current = _session(s, visitor, key, session, at, ctx.user_agent, ctx.locale, bot) if keeps_history else None
    if current is not None and person is not None:
        s.links.seen(visitor, person, key, at)
    verified: dict[UUID, bool] = {}
    kept: list[e.Event] = []
    rejected = 0
    seen: set[tuple[str, str, str]] = set()  # one batch says each thing happened to each subject only once
    for raw in events:
        try:
            item = rules.clean(raw if isinstance(raw, dict) else {}, at)
            place = raw.get("place")
            place = place if isinstance(place, UUID) or place is None else UUID(str(place))
        except (Rejected, ValueError, TypeError, AttributeError):
            rejected += 1
            continue
        if item.get("subject_id"):
            once = (item["kind"], item.get("subject_type", ""), item["subject_id"])
            if once in seen:
                rejected += 1
                continue
            seen.add(once)
        if place is not None and person is not None and place not in verified:
            verified[place] = _member(person, place)
        kept.append(e.Event(id=new_id(), received_at=at, source=e.BROWSER, visitor=visitor if keeps_history else None,
                            key=key, session=current.id if current else None, container_id=place,
                            verified=bool(place and verified.get(place)), bot=bot, **item))
    if kept:
        s.events.add_many(kept)
    if current is not None:
        current.last_seen_at = max([current.last_seen_at, *[x.at for x in kept]])
        current.events += len(kept)
        current.page_views += sum(1 for x in kept if x.kind == e.PAGE_VIEW)
        views = [x for x in kept if x.kind == e.PAGE_VIEW]
        if views:
            current.entry_route = current.entry_route or views[0].route
            current.last_route = views[-1].route
        s.sessions.save(current)
    return {"accepted": len(kept), "rejected": rejected, "duplicate": False,
            "session": str(current.id) if current else None, "consent": level}


def record(kind: str, subject_type: str, subject_id: Any, *, person: UUID | None = None,
           container: UUID | None = None, value: Decimal | None = None, props: dict[str, Any] | None = None,
           at: datetime | None = None) -> bool:
    """What a package saw happen, recorded by the server: verified, and keyed only if the person allows it."""
    if kind not in e.KINDS:
        raise ValueError(f"unknown analytics kind {kind!r}")
    level = people.level_of(person)
    key = people.key_of(person) if (person is not None and rules.allows(level, e.ANALYTICS)) else ""
    when = at or now()
    store().events.add_many([e.Event(
        id=new_id(), at=when, received_at=now(), kind=kind, source=e.SERVER, key=key, container_id=container,
        verified=True, subject_type=subject_type, subject_id=str(subject_id)[:64], value=value,
        props={k: v for k, v in (props or {}).items() if isinstance(v, (str, int, float, bool))})])
    return True
