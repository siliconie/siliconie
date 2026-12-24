"""Learning: enrol, work through the lessons (in order where the course says so), finish quiz lessons by passing
their quiz, and complete the course."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain.errors import Refused
from .building import in_order
from .events import Completed, LessonDone
from .ports import now, quizzes, store


def _published(ctx: Context, key: UUID) -> e.Course:
    c = store().courses.get(key)
    if c is None or c.container_id != ctx.container.id or c.status != e.PUBLISHED:
        raise Refused("no_such_course")
    if not containers.is_member(ctx.actor.id, c.container_id, through_ancestors=True):
        raise Refused("no_such_course")
    return c


def enrol(ctx: Context, key: UUID) -> e.Learner:
    c = _published(ctx, key)
    found = store().learners.find(c.id, ctx.actor.id)
    if found is not None:
        if found.status == e.LEFT:
            found.status = e.LEARNING
            store().learners.save(found)
        return found
    if not c.open_to_enrol:
        raise Refused("course_closed_to_enrol")
    x = e.Learner(id=new_id(), course_id=c.id, container_id=c.container_id, person_id=ctx.actor.id, started_at=now())
    store().learners.add(x)
    return x


def mine(ctx: Context, key: UUID) -> tuple[e.Course, e.Learner]:
    c = store().courses.get(key)
    x = store().learners.find(key, ctx.actor.id) if c and c.container_id == ctx.container.id else None
    if x is None:
        raise Refused("no_such_course_enrolment")
    return c, x


def leave(ctx: Context, key: UUID) -> e.Learner:
    _, x = mine(ctx, key)
    if x.status == e.LEARNING:
        x.status = e.LEFT
        store().learners.save(x)
    return x


def states(c: e.Course, x: e.Learner | None) -> dict[UUID, str]:
    """Each lesson: done, open, or locked."""
    done = {d.lesson_id for d in store().done.of(x.id)} if x else set()
    out, before_done = {}, True
    for lesson in in_order(c.id):
        if lesson.id in done:
            out[lesson.id] = "done"
        elif x is not None and (not c.in_order or before_done):
            out[lesson.id] = "open"
        else:
            out[lesson.id] = "locked"
        before_done = before_done and lesson.id in done
    return out


def open_lesson(ctx: Context, key: UUID) -> tuple[e.Lesson, e.Learner, str]:
    lesson = store().lessons.get(key)
    if lesson is None:
        raise Refused("no_such_lesson")
    c, x = mine(ctx, lesson.course_id)
    state = states(c, x)[lesson.id]
    if state == "locked":
        raise Refused("lesson_locked")
    x.last_lesson_id = lesson.id
    store().learners.save(x)
    return lesson, x, state


def finish(ctx: Context, key: UUID) -> e.Learner:
    """Mark a text or video lesson done. A quiz lesson is done by passing its quiz."""
    lesson, x, _ = open_lesson(ctx, key)
    if lesson.kind == e.QUIZ:
        if not _quiz_passed(lesson.quiz_id, x.person_id):
            raise Refused("pass_the_quiz_first")
    _done(x, lesson)
    return x


def _quiz_passed(quiz: UUID | None, person: UUID) -> bool:
    link = quizzes()
    if quiz is None or link is None:
        return False
    best = link.best(quiz, person)
    return bool(best and best["passed"] is not False)


def _done(x: e.Learner, lesson: e.Lesson) -> None:
    if store().done.has(x.id, lesson.id):
        return
    store().done.add(e.Done(id=new_id(), learner_id=x.id, lesson_id=lesson.id, at=now()))
    from siliconie.kernel.isolation import system_context

    with system_context(x.container_id) as ctx:
        ctx.emit(LessonDone(lesson=lesson.id, course=x.course_id, container=x.container_id, person=x.person_id))
        c = store().courses.get(x.course_id)
        if x.status != e.COMPLETE and all(v == "done" for v in states(c, x).values()):
            x.status, x.completed_at = e.COMPLETE, now()
            store().learners.save(x)
            ctx.emit(Completed(course=c.id, container=c.container_id, person=x.person_id, title=c.title))


def quiz_finished(quiz: UUID, person: UUID) -> None:
    """A quiz was finished: quiz lessons using it are done for that person, if passed."""
    if not _quiz_passed(quiz, person):
        return
    for lesson in store().lessons.with_quiz(quiz):
        x = store().learners.find(lesson.course_id, person)
        if x is not None and x.status != e.LEFT:
            c = store().courses.get(lesson.course_id)
            if states(c, x)[lesson.id] != "locked":
                _done(x, lesson)


def progress(c: e.Course, x: e.Learner) -> dict[str, Any]:
    s = states(c, x)
    done = sum(1 for v in s.values() if v == "done")
    return {"status": x.status, "done": done, "lessons": len(s), "percent": round(done * 100 / len(s)) if s else 0,
            "started_at": x.started_at, "completed_at": x.completed_at, "last_lesson": x.last_lesson_id}
