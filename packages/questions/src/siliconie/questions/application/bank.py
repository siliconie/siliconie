"""Writing questions and pools."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .ports import as_uuid, now, store, used


def question(ctx: Context, key: UUID) -> e.Question:
    q = store().questions.get(key)
    if q is None or q.container_id != ctx.container.id:
        raise Refused("no_such_question")
    return q


def _fill(q: e.Question, given: dict[str, Any]) -> None:
    if "prompt" in given:
        q.prompt = rules.text(given["prompt"], "prompt", 4000, needed=True)
    if "points" in given:
        points = rules.number(given["points"], "points")
        if not Decimal("0.25") <= points <= 1000:
            raise Rejected("points", "out_of_range")
        q.points = points.quantize(Decimal("0.01"))
    if "difficulty" in given:
        if given["difficulty"] not in (1, 2, 3, 4, 5):
            raise Rejected("difficulty", "difficulty_one_to_five")
        q.difficulty = given["difficulty"]
    if "tags" in given:
        q.tags = rules.tags(given["tags"])
    if "explanation" in given:
        q.explanation = rules.text(given["explanation"], "explanation", 2000)
    if "media" in given:
        m = given["media"] if isinstance(given["media"], dict) else {}
        q.media = {k: rules.text(m.get(k), "media", 500) for k in ("image", "audio", "alt") if m.get(k)}
    if any(k in given for k in ("kind", "options", "key")):
        q.options, q.key = rules.shape(given.get("kind", q.kind), given.get("options", q.options),
                                       given.get("key", q.key))
        q.kind = given.get("kind", q.kind)


def create(ctx: Context, given: dict[str, Any]) -> e.Question:
    at = now()
    q = e.Question(id=new_id(), container_id=ctx.container.id, kind=given.get("kind") or "", prompt="",
                   created_by=ctx.actor.id, created_at=at, changed_at=at)
    _fill(q, {"prompt": "", "options": [], "key": {}, **given, "kind": q.kind})
    store().questions.add(q)
    return q


def change(ctx: Context, key: UUID, given: dict[str, Any]) -> e.Question:
    q = question(ctx, key)
    if "kind" in given and given["kind"] != q.kind and used("question", q.id):
        raise Refused("question_in_use")
    _fill(q, given)
    q.changed_at = now()
    store().questions.save(q)
    return q


def archive(ctx: Context, key: UUID, *, restore: bool = False) -> e.Question:
    q = question(ctx, key)
    q.status = e.ACTIVE if restore else e.ARCHIVED
    q.changed_at = now()
    store().questions.save(q)
    return q


def remove(ctx: Context, key: UUID) -> None:
    q = question(ctx, key)
    if used("question", q.id):
        raise Refused("question_in_use")
    store().questions.remove(q.id)


def pool(ctx: Context, key: UUID) -> e.Pool:
    p = store().pools.get(key)
    if p is None or p.container_id != ctx.container.id:
        raise Refused("no_such_pool")
    return p


def set_pool(ctx: Context, key: UUID | None, given: dict[str, Any]) -> e.Pool:
    p = e.Pool(id=new_id(), container_id=ctx.container.id, name="", created_at=now()) if key is None else pool(ctx, key)
    if key is None or "name" in given:
        p.name = rules.text(given.get("name"), "name", 80, needed=True)
    if "description" in given:
        p.description = rules.text(given["description"], "description", 1000)
    if "questions" in given:
        ids = [as_uuid(x, "questions") for x in given["questions"] or []]
        found = store().questions.many(ids)
        if len(found) != len(set(ids)) or any(q.container_id != ctx.container.id for q in found):
            raise Rejected("questions", "no_such_question_here")
        p.questions = [str(x) for x in dict.fromkeys(ids)]
    if "tags" in given:
        p.tags = rules.tags(given["tags"])
    if "kinds" in given:
        kinds = given["kinds"] or []
        if any(k not in e.KINDS for k in kinds):
            raise Rejected("kinds", "invalid_question_kind")
        p.kinds = list(dict.fromkeys(kinds))
    for side in ("lowest", "highest"):
        if side in given:
            if given[side] not in (1, 2, 3, 4, 5):
                raise Rejected(side, "difficulty_one_to_five")
            setattr(p, side, given[side])
    if p.lowest > p.highest:
        raise Rejected("highest", "difficulty_range")
    if not p.questions and not p.tags and not p.kinds and (p.lowest, p.highest) == (1, 5) and key is None \
            and not given.get("everything"):
        raise Rejected("questions", "pool_needs_questions_or_tags")
    (store().pools.add if key is None else store().pools.save)(p)
    return p


def remove_pool(ctx: Context, key: UUID) -> None:
    p = pool(ctx, key)
    if used("pool", p.id):
        raise Refused("pool_in_use")
    store().pools.remove(p.id)


def in_pool(p: e.Pool) -> list[e.Question]:
    """The active questions a pool may draw from."""
    if p.questions:
        found = [q for q in store().questions.many([UUID(x) for x in p.questions]) if q.status == e.ACTIVE]
        return [q for q in found if (not p.kinds or q.kind in p.kinds) and p.lowest <= q.difficulty <= p.highest]
    return store().questions.matching(p.container_id, tags=p.tags, kinds=p.kinds, lowest=p.lowest,
                                      highest=p.highest)
