"""A place's training, for its HR people (``manage``)."""
from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import date, datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import courses, enrolments
from ..application.ports import refusals, store
from ..domain import entities as e
from . import shapes

MANAGE = ["manage"]
READ, WRITE = "training.read", "training.manage"
PERMISSIONS = [READ, WRITE]


def given_of(data: Any, leave: tuple[str, ...] = ("id",)) -> dict[str, Any]:
    return {f.name: v for f in fields(data) if f.name not in leave and (v := getattr(data, f.name)) is not None}


@dataclass
class One:
    id: UUID


# -- courses --------------------------------------------------------------------------------------------------------
@dataclass
class CourseFilter(Page):
    status: str = ""  # active or retired


@query("training.course.list", permission=READ, audiences=MANAGE)
def course_list(ctx: Context, data: CourseFilter) -> dict[str, Any]:
    out = page_of(ctx, lambda after, limit: store().courses.page(
        ctx.container.id, after, limit, status=data.status if data.status in (e.ACTIVE, e.RETIRED) else ""),
        data, lambda c: c)
    return {**out, "items": [shapes.course(c, counts=True) for c in out["items"]]}


@query("training.course.show", permission=READ, audiences=MANAGE)
def course_show(ctx: Context, data: One) -> dict[str, Any]:
    """A course, how many are at each status, how many are overdue, its rating, and its sessions."""
    with refusals():
        c = courses.course(ctx, data.id)
    return {**shapes.course(c, counts=True), "sessions": [shapes.session(s) for s in store().sessions.of_course(c.id)]}


@dataclass
class CourseDetails:
    title: str | None = None
    description: str | None = None
    provider: str | None = None  # who runs it: in house, or a school
    mode: str | None = None  # in_person, online, self_paced or blended
    hours: str | None = None
    cost: str | None = None
    currency: str | None = None
    pass_mark: str | None = None  # out of 100: a score below it fails
    skills: list[Any] | None = None  # [{"skill", "level"}] held once passed, with skills
    certificate: dict[str, Any] | None = None  # {"title", "kind", "valid_months"} kept once passed, with credentials
    open_to_requests: bool | None = None  # members may ask to join


@command("training.course.create", permission=WRITE, audiences=MANAGE)
def course_create(ctx: Context, data: CourseDetails) -> dict[str, Any]:
    with refusals():
        return shapes.course(courses.create(ctx, given_of(data)))


@dataclass(kw_only=True)
class UpdateCourse(CourseDetails):
    id: UUID


@command("training.course.update", permission=WRITE, audiences=MANAGE)
def course_update(ctx: Context, data: UpdateCourse) -> dict[str, Any]:
    with refusals():
        return shapes.course(courses.change(ctx, data.id, given_of(data)))


@dataclass
class Retire:
    id: UUID
    retired: bool = True


@command("training.course.retire", permission=WRITE, audiences=MANAGE)
def course_retire(ctx: Context, data: Retire) -> dict[str, Any]:
    """Retired: no new enrolments or sessions; those under way finish. ``retired: false`` brings it back."""
    with refusals():
        return shapes.course(courses.retire(ctx, data.id, data.retired))


# -- sessions -------------------------------------------------------------------------------------------------------
@dataclass
class SessionDetails:
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    where: str | None = None
    trainer: str | None = None
    seats: int | None = None
    note: str | None = None


@dataclass(kw_only=True)
class AddSession(SessionDetails):
    course: UUID


@command("training.session.create", permission=WRITE, audiences=MANAGE)
def session_create(ctx: Context, data: AddSession) -> dict[str, Any]:
    with refusals():
        return shapes.session(courses.add_session(ctx, data.course, given_of(data, ("course",))))


@dataclass(kw_only=True)
class ChangeSession(SessionDetails):
    id: UUID


@command("training.session.update", permission=WRITE, audiences=MANAGE)
def session_update(ctx: Context, data: ChangeSession) -> dict[str, Any]:
    with refusals():
        return shapes.session(courses.change_session(ctx, data.id, given_of(data)))


@dataclass
class EndSession:
    id: UUID
    status: str  # held, or cancelled with a note
    note: str = ""


@command("training.session.end", permission=WRITE, audiences=MANAGE)
def session_end(ctx: Context, data: EndSession) -> dict[str, Any]:
    """Held, or cancelled: those in it stay enrolled in the course, for another session."""
    with refusals():
        return shapes.session(courses.end_session(ctx, data.id, data.status, data.note))


# -- enrolments -----------------------------------------------------------------------------------------------------
@dataclass
class EnrolmentFilter:
    course: UUID | None = None
    session: UUID | None = None
    person: UUID | None = None
    status: str = ""
    overdue: bool = False  # only those still going after their due day


@query("training.enrolment.list", permission=READ, audiences=MANAGE)
def enrolment_list(ctx: Context, data: EnrolmentFilter) -> dict[str, Any]:
    from ..application.ports import today

    found = store().enrolments.of(ctx.container.id, course=data.course, session=data.session, person=data.person,
                                  status=data.status if data.status in e.ENROLMENT_STATUSES else "")
    if data.overdue:
        found = [x for x in found if x.status in e.GOING and x.due_on and x.due_on < today()]
    return {"items": shapes.enrolments(found)}


@dataclass
class Enrol:
    course: UUID
    people: list[UUID]
    session: UUID | None = None
    due_on: date | None = None  # when they must be done by


@command("training.enrolment.add", permission=WRITE, audiences=MANAGE)
def enrolment_add(ctx: Context, data: Enrol) -> dict[str, Any]:
    """Enrol up to 200 people. Anyone enrolled already stays as they are; a request they made is approved."""
    with refusals():
        return {"items": shapes.enrolments(enrolments.add(ctx, data.course, data.people, session=data.session,
                                                          due_on=data.due_on))}


@dataclass
class Decide:
    id: UUID
    approve: bool
    reason: str = ""  # needed to decline


@command("training.enrolment.decide", permission=WRITE, audiences=MANAGE)
def enrolment_decide(ctx: Context, data: Decide) -> dict[str, Any]:
    with refusals():
        return shapes.enrolments([enrolments.decide(ctx, data.id, data.approve, data.reason, as_staff=True)])[0]


@dataclass
class Move:
    id: UUID
    session: str | None = None  # another session of the course, or "" for none
    due_on: date | None = None


@command("training.enrolment.move", permission=WRITE, audiences=MANAGE)
def enrolment_move(ctx: Context, data: Move) -> dict[str, Any]:
    with refusals():
        return shapes.enrolments([enrolments.move(ctx, data.id, data.session, data.due_on)])[0]


@dataclass
class Finish:
    id: UUID
    score: str | None = None  # out of 100: decides with the course's pass mark
    passed: bool | None = None  # without a pass mark: yes unless said


@command("training.enrolment.finish", permission=WRITE, audiences=MANAGE)
def enrolment_finish(ctx: Context, data: Finish) -> dict[str, Any]:
    """Completed or failed. Passing keeps the course's certificate (credentials) and skills (skills) for them."""
    with refusals():
        return shapes.enrolments([enrolments.finish(ctx, data.id, data.score, data.passed)])[0]


@dataclass
class Withdraw:
    id: UUID
    reason: str


@command("training.enrolment.withdraw", permission=WRITE, audiences=MANAGE)
def enrolment_withdraw(ctx: Context, data: Withdraw) -> dict[str, Any]:
    with refusals():
        return shapes.enrolments([enrolments.withdraw(ctx, data.id, data.reason, as_staff=True)])[0]


OPERATIONS = [course_list, course_show, course_create, course_update, course_retire, session_create, session_update,
              session_end, enrolment_list, enrolment_add, enrolment_decide, enrolment_move, enrolment_finish,
              enrolment_withdraw]
