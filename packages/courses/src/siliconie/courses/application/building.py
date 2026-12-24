"""Building a course: its details, units and lessons, in order."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain.errors import Refused, Rejected
from .ports import as_uuid, now, quizzes, store


def _text(value: Any, field: str, most: int, *, needed: bool = False) -> str:
    said = str(value or "").strip()
    if needed and not said:
        raise Rejected(field, "required")
    if len(said) > most:
        raise Rejected(field, "too_long")
    return said


def course(ctx: Context, key: UUID) -> e.Course:
    c = store().courses.get(key)
    if c is None or c.container_id != ctx.container.id:
        raise Refused("no_such_course")
    return c


def set_course(ctx: Context, key: UUID | None, given: dict[str, Any]) -> e.Course:
    c = (e.Course(id=new_id(), container_id=ctx.container.id, title="", created_by=ctx.actor.id, created_at=now())
         if key is None else course(ctx, key))
    if key is None or "title" in given:
        c.title = _text(given.get("title"), "title", 120, needed=True)
    if "summary" in given:
        c.summary = _text(given["summary"], "summary", 2000)
    if "picture" in given:
        c.picture = _text(given["picture"], "picture", 500)
    for f in ("in_order", "open_to_enrol"):
        if f in given:
            setattr(c, f, bool(given[f]))
    (store().courses.add if key is None else store().courses.save)(c)
    return c


def publish(ctx: Context, key: UUID, status: str) -> e.Course:
    c = course(ctx, key)
    if status == e.PUBLISHED and not store().lessons.of(c.id):
        raise Refused("course_has_no_lessons")
    c.status = status
    if status == e.PUBLISHED and c.published_at is None:
        c.published_at = now()
    store().courses.save(c)
    return c


def remove(ctx: Context, key: UUID) -> None:
    c = course(ctx, key)
    if store().learners.of(c.id):
        raise Refused("course_has_learners")
    for lesson in store().lessons.of(c.id):
        store().lessons.remove(lesson.id)
    for u in store().units.of(c.id):
        store().units.remove(u.id)
    store().courses.remove(c.id)


def unit(ctx: Context, key: UUID) -> e.Unit:
    u = store().units.get(key)
    if u is None or store().courses.get(u.course_id).container_id != ctx.container.id:
        raise Refused("no_such_unit")
    return u


def set_unit(ctx: Context, key: UUID | None, given: dict[str, Any]) -> e.Unit:
    if key is None:
        c = course(ctx, as_uuid(given.get("course"), "course") or _missing("course"))
        u = e.Unit(id=new_id(), course_id=c.id, title="", position=len(store().units.of(c.id)))
    else:
        u = unit(ctx, key)
    if key is None or "title" in given:
        u.title = _text(given.get("title"), "title", 120, needed=True)
    (store().units.add if key is None else store().units.save)(u)
    if "position" in given:
        _move(store().units, store().units.of(u.course_id), u.id, given["position"])
    return u


def remove_unit(ctx: Context, key: UUID) -> None:
    u = unit(ctx, key)
    if any(x.unit_id == u.id for x in store().lessons.of(u.course_id)):
        raise Refused("unit_has_lessons")
    store().units.remove(u.id)


def lesson(ctx: Context, key: UUID) -> e.Lesson:
    x = store().lessons.get(key)
    if x is None or store().courses.get(x.course_id).container_id != ctx.container.id:
        raise Refused("no_such_lesson")
    return x


def _check_quiz(ctx: Context, key: Any) -> UUID:
    qid = as_uuid(key, "quiz") or _missing("quiz")
    link = quizzes()
    if link is None:
        raise Rejected("quiz", "quizzes_not_installed")
    found = link.quiz(qid)
    if found is None or found["container"] != ctx.container.id:
        raise Rejected("quiz", "no_such_quiz_here")
    return qid


def set_lesson(ctx: Context, key: UUID | None, given: dict[str, Any]) -> e.Lesson:
    if key is None:
        u = unit(ctx, as_uuid(given.get("unit"), "unit") or _missing("unit"))
        x = e.Lesson(id=new_id(), course_id=u.course_id, unit_id=u.id, title="",
                     position=sum(1 for y in store().lessons.of(u.course_id) if y.unit_id == u.id))
    else:
        x = lesson(ctx, key)
    if key is None or "title" in given:
        x.title = _text(given.get("title"), "title", 160, needed=True)
    if "kind" in given:
        if given["kind"] not in e.KINDS:
            raise Rejected("kind", "invalid_lesson_kind")
        x.kind = given["kind"]
    if "body" in given:
        x.body = _text(given["body"], "body", 100_000)
    if "video" in given:
        x.video = _text(given["video"], "video", 500)
    if "quiz" in given:
        x.quiz_id = _check_quiz(ctx, given["quiz"]) if given["quiz"] else None
    if "minutes" in given:
        if given["minutes"] is not None and (not isinstance(given["minutes"], int) or not 1 <= given["minutes"] <= 600):
            raise Rejected("minutes", "out_of_range")
        x.minutes = given["minutes"]
    if x.kind == e.QUIZ and x.quiz_id is None:
        raise Rejected("quiz", "required")
    if x.kind == e.VIDEO and not x.video:
        raise Rejected("video", "required")
    (store().lessons.add if key is None else store().lessons.save)(x)
    if "position" in given:
        _move(store().lessons, [y for y in store().lessons.of(x.course_id) if y.unit_id == x.unit_id], x.id,
              given["position"])
    return x


def remove_lesson(ctx: Context, key: UUID) -> None:
    x = lesson(ctx, key)
    store().lessons.remove(x.id)


def _move(rows: Any, siblings: list[Any], key: UUID, position: Any) -> None:
    if not isinstance(position, int):
        raise Rejected("position", "invalid")
    order = sorted(siblings, key=lambda y: (y.position, str(y.id)))
    mine = next(y for y in order if y.id == key)
    order.remove(mine)
    order.insert(max(0, min(position, len(order))), mine)
    for i, y in enumerate(order):
        if y.position != i:
            y.position = i
            rows.save(y)


def outline(course_id: UUID) -> list[tuple[e.Unit, list[e.Lesson]]]:
    """Units in order, each with its lessons in order."""
    lessons = store().lessons.of(course_id)
    return [(u, sorted((x for x in lessons if x.unit_id == u.id), key=lambda y: (y.position, str(y.id))))
            for u in sorted(store().units.of(course_id), key=lambda y: (y.position, str(y.id)))]


def in_order(course_id: UUID) -> list[e.Lesson]:
    return [x for _, xs in outline(course_id) for x in xs]


def _missing(field: str) -> UUID:
    raise Rejected(field, "required")
