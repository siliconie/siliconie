"""Rating things, replying and hiding."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Replied, Saved
from .ports import About, as_uuid, now, store, subject_of


def about(ctx: Context, type_: str, subject: str) -> About:
    found = subject_of(type_).describe(ctx, str(subject))
    if found is None:
        raise Refused("no_such_subject")
    return found


def rate(ctx: Context, given: dict[str, Any]) -> e.Rating:
    type_, subject = str(given.get("type") or ""), str(given.get("subject") or "")
    plug = subject_of(type_)
    if plug.describe(ctx, subject) is None:
        raise Refused("no_such_subject")
    me = ctx.actor.id
    if not plug.may_rate(ctx, subject, me):
        raise Refused("may_not_rate")
    score, criteria, text = rules.score(given.get("score")), rules.criteria(given.get("criteria")), \
        rules.text(given.get("text"))
    s = store().ratings
    r = s.of_person(type_, subject, me)
    if r is None:
        r = e.Rating(id=new_id(), container_id=ctx.container.id, type=type_, subject_id=subject, person_id=me,
                     score=score, criteria=criteria, text=text, created_at=now(), updated_at=now())
        s.add(r)
    else:
        r.score, r.criteria, r.text, r.updated_at = score, criteria, text, now()
        s.save(r)
    ctx.emit(Saved(rating=r.id, container=r.container_id, type=type_, subject=subject, person=me))
    ctx.changed("ratings.rating", resource=r.id)
    return r


def one(ctx: Context, key: Any) -> e.Rating:
    r = store().ratings.get(as_uuid(key, "no_such_rating"))
    if r is None or r.container_id != ctx.container.id:
        raise Refused("no_such_rating")
    return r


def withdraw(ctx: Context, key: Any) -> None:
    r = one(ctx, key)
    if r.person_id != ctx.actor.id:
        raise Refused("no_such_rating")
    store().ratings.delete(r.id)
    ctx.changed("ratings.rating", resource=r.id)


def reply(ctx: Context, key: Any, words: Any) -> e.Rating:
    r = one(ctx, key)
    if r.person_id == ctx.actor.id:
        raise Refused("reply_to_own")
    r.reply = rules.text(words, "reply", 1000)
    r.replied_by, r.replied_at = (ctx.actor.id, now()) if r.reply else (None, None)
    store().ratings.save(r)
    if r.reply:
        ctx.emit(Replied(rating=r.id, container=r.container_id, person=r.person_id))
    ctx.changed("ratings.rating", resource=r.id)
    return r


def hide(ctx: Context, key: Any, hidden: bool, reason: Any) -> e.Rating:
    r = one(ctx, key)
    why = rules.text(reason, "reason", 300)
    if hidden and len(why) < 5:
        raise Rejected("reason", "reason_needed")
    r.hidden, r.hidden_reason, r.hidden_by = hidden, why if hidden else "", ctx.actor.id if hidden else None
    store().ratings.save(r)
    ctx.changed("ratings.rating", resource=r.id)
    return r
