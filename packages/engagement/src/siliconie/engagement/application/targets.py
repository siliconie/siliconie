"""What a target's own package asks of engagement: record who was mentioned in it, who follows it, and forget it
once it is gone."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from . import events as ev
from .ports import now, owner_of, refusals, store

MENTIONS_MAX = 50


def mention(ctx: Context, target_type: str, target_id: str, people: Iterable[UUID]) -> list[UUID]:
    """Set who is mentioned in a target, such as a message as sent or as edited: the target's package decides who
    may be mentioned (in a thread, its participants). Only people newly mentioned are told. Nobody mentions
    themself. Answers who is mentioned now."""
    with refusals():
        target = e.Target(rules.target_type(target_type), rules.target_id(target_id))
    owner = owner_of(target.type)
    place = owner.place(ctx, target.id)
    if place is None:
        return []
    place = place if isinstance(place, UUID) else UUID(str(place))
    if not rules.check_rules(owner.rules(ctx, target.id)).allows(e.MENTION):
        return []
    person = ctx.actor.id
    wanted = list(dict.fromkeys(p for p in people if p != person))[:MENTIONS_MAX]
    s = store()
    there = {m.mentioned_id: m for m in s.mentions.of_target(target)}
    gone = [m.id for pid, m in there.items() if pid not in wanted]
    if gone:
        s.mentions.delete(gone)
    for pid in wanted:
        if pid in there:
            continue
        s.mentions.add(e.Mention(id=new_id(), container_id=place, target_type=target.type, target_id=target.id,
                                 person_id=person, mentioned_id=pid, created_at=now()))
        ctx.emit(ev.Mentioned(target_type=target.type, target_id=target.id, container=place, person=person,
                              mentioned=pid))
    return wanted


def followers(target_type: str, target_id: str, limit: int = 10000) -> list[UUID]:
    return store().follows.followers(e.Target(target_type, str(target_id)), limit)


def forget(target_type: str, target_id: Any) -> int:
    """Remove everything about a target that is gone: reactions, ratings, bookmarks, follows, shares, mentions,
    reports and its counter."""
    return store().forgetting.target(e.Target(target_type, str(target_id)))
