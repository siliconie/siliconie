"""Courses, for the people who run a place (``manage``): build courses of units and lessons, publish them, and see
learners' progress."""
from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Any
from uuid import UUID

from siliconie.identity.interface import api as identity
from siliconie.kernel import Context, command, query

from ..application import building, learning
from ..application.ports import refusals, store
from ..domain import entities as e
from . import shapes

MANAGE = ["manage"]
READ, WRITE = "courses.read", "courses.manage"
PERMISSIONS = [READ, WRITE]


def given_of(data: Any) -> dict[str, Any]:
    return {f.name: v for f in fields(data) if f.name != "id" and (v := getattr(data, f.name)) is not None}


@dataclass
class Listing:
    status: str = ""


@query("courses.course.list", permission=READ, audiences=MANAGE)
def course_list(ctx: Context, data: Listing) -> dict[str, Any]:
    return {"items": [shapes.course(c) for c in store().courses.of(ctx.container.id, status=data.status)]}


@dataclass
class One:
    id: UUID


@query("courses.course.show", permission=READ, audiences=MANAGE)
def course_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.outline(building.course(ctx, data.id), staff=True)


@dataclass
class CourseSet:
    id: UUID | None = None  # none: a new course
    title: str | None = None
    summary: str | None = None
    picture: str | None = None
    in_order: bool | None = None  # each lesson opens once the one before is done
    open_to_enrol: bool | None = None


@command("courses.course.set", permission=WRITE, audiences=MANAGE)
def course_set(ctx: Context, data: CourseSet) -> dict[str, Any]:
    with refusals():
        return shapes.outline(building.set_course(ctx, data.id, given_of(data)), staff=True)


@command("courses.course.publish", permission=WRITE, audiences=MANAGE)
def course_publish(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.course(building.publish(ctx, data.id, e.PUBLISHED))


@command("courses.course.archive", permission=WRITE, audiences=MANAGE)
def course_archive(ctx: Context, data: One) -> dict[str, Any]:
    """Stop showing a course; its learners keep their progress."""
    with refusals():
        return shapes.course(building.publish(ctx, data.id, e.ARCHIVED))


@command("courses.course.remove", permission=WRITE, audiences=MANAGE)
def course_remove(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        building.remove(ctx, data.id)
    return {"removed": True}


@dataclass
class UnitSet:
    id: UUID | None = None
    course: UUID | None = None  # for a new unit
    title: str | None = None
    position: int | None = None


@command("courses.unit.set", permission=WRITE, audiences=MANAGE)
def unit_set(ctx: Context, data: UnitSet) -> dict[str, Any]:
    with refusals():
        u = building.set_unit(ctx, data.id, given_of(data))
        return shapes.outline(store().courses.get(u.course_id), staff=True)


@command("courses.unit.remove", permission=WRITE, audiences=MANAGE)
def unit_remove(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        u = building.unit(ctx, data.id)
        building.remove_unit(ctx, data.id)
        return shapes.outline(store().courses.get(u.course_id), staff=True)


@dataclass
class LessonSet:
    id: UUID | None = None
    unit: UUID | None = None  # for a new lesson
    title: str | None = None
    kind: str | None = None  # text, video, quiz
    body: str | None = None
    video: str | None = None
    quiz: UUID | None = None
    minutes: int | None = None
    position: int | None = None


@command("courses.lesson.set", permission=WRITE, audiences=MANAGE)
def lesson_set(ctx: Context, data: LessonSet) -> dict[str, Any]:
    with refusals():
        return shapes.lesson(building.set_lesson(ctx, data.id, given_of(data)))


@query("courses.lesson.show", permission=READ, audiences=MANAGE)
def lesson_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.lesson(building.lesson(ctx, data.id))


@command("courses.lesson.remove", permission=WRITE, audiences=MANAGE)
def lesson_remove(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        building.remove_lesson(ctx, data.id)
    return {"removed": True}


@query("courses.learners", permission=READ, audiences=MANAGE)
def learners(ctx: Context, data: One) -> dict[str, Any]:
    """Everyone enrolled in a course and how far they are."""
    with refusals():
        c = building.course(ctx, data.id)
    found = store().learners.of(c.id)
    names = identity.actors([x.person_id for x in found])
    return {"items": [{"person": x.person_id, "name": names[x.person_id].display_name if x.person_id in names
                       else "", **learning.progress(c, x)} for x in found]}


OPERATIONS = [course_list, course_show, course_set, course_publish, course_archive, course_remove, unit_set,
              unit_remove, lesson_set, lesson_show, lesson_remove, learners]
