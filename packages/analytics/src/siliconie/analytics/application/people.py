"""Who an event belongs to: a person's pseudonymous key and how much they let analytics keep."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import Context

from ..domain import entities as e
from ..domain import rules
from .events import ConsentChanged
from .ports import now, store




def key_version(ctx: Context | None = None) -> int:
    try:
        return int(ctx.settings("analytics.key_version")) if ctx is not None else 1
    except Exception:
        return 1


def key_of(person: UUID, ctx: Context | None = None) -> str:
    return rules.key_for(store().secret(), key_version(ctx), person)


def default_level(ctx: Context | None) -> str:
    try:
        level = ctx.settings("analytics.default_consent") if ctx is not None else e.ANALYTICS
    except Exception:
        level = e.ANALYTICS
    return level if level in e.CONSENTS else e.ANALYTICS


def level_of(person: UUID | None, ctx: Context | None = None) -> str:
    """How much a person lets analytics keep: what they chose, or the platform's default."""
    if person is None:
        return default_level(ctx)
    found = store().consents.get(person)
    return found.level if found else default_level(ctx)


def set_level(ctx: Context, level: str) -> e.Consent:
    rules.check_consent(level)
    item = e.Consent(person_id=ctx.actor.id, level=level, at=now())
    store().consents.save(item)
    if level == e.ESSENTIAL:  # a history they no longer allow goes at once
        forget(ctx.actor.id, ctx)
    ctx.emit(ConsentChanged(person=ctx.actor.id, level=level))
    ctx.changed("level")
    return item


def forget(person: UUID, ctx: Context | None = None) -> int:
    """Everything kept about a person under their key, and the browsers seen as them; how many events went."""
    s = store()
    visitors = [link.visitor for link in s.links.of_person(person)]
    keys = list({key_of(person, ctx), *[link.key for link in s.links.of_person(person)]})
    gone = s.events.forget(keys, visitors)
    s.sessions.forget(keys, visitors)
    return gone
