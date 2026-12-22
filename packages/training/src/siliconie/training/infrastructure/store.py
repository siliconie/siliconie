"""Training's records in Django."""
from __future__ import annotations

from collections.abc import Collection
from dataclasses import fields
from typing import Any
from uuid import UUID


from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


class _Rows:
    def __init__(self, model: Any, entity: Any, keys: dict[str, str] | None = None) -> None:
        self.model, self.entity = model, entity
        self.names = [f.name for f in fields(entity)]
        self.keys = keys or {}

    def out(self, row: Any) -> Any:
        return self.entity(**{k: getattr(row, self.keys.get(k, k)) for k in self.names}) if row is not None else None

    def all(self, rows: Any) -> list[Any]:
        return [self.out(r) for r in rows]

    def values(self, item: Any) -> dict[str, Any]:
        return {self.keys.get(k, k): getattr(item, k) for k in self.names}

    def get(self, key: UUID) -> Any:
        return self.out(self.model.objects.filter(id=key).first())

    def locked(self, key: UUID) -> Any:
        return self.out(self.model.objects.select_for_update().filter(id=key).first())

    def many(self, ids: Collection[UUID]) -> list[Any]:
        return self.all(self.model.objects.filter(id__in=list(ids)).order_by("id"))

    def add(self, item: Any) -> None:
        self.model.objects.create(**self.values(item))

    def save(self, item: Any) -> None:
        values = self.values(item)
        values.pop("id")
        self.model.objects.filter(id=item.id).update(**values)

    def remove(self, key: UUID) -> None:
        self.model.objects.filter(id=key).delete()


def _paged(rows: Any, after: str | None, limit: int) -> Any:
    if after:
        rows = rows.filter(id__lt=after)
    return rows.order_by("-id")[:limit]


class Courses(_Rows):
    def page(self, place: UUID, after: str | None, limit: int, *, status: str = "") -> list[e.Course]:
        rows = m.Course.objects.filter(container_id=place)
        if status:
            rows = rows.filter(status=status)
        return self.all(_paged(rows, after, limit))


class Sessions(_Rows):
    def of_course(self, course_id: UUID, *, status: str = "") -> list[e.Session]:
        rows = m.Session.objects.filter(course_id=course_id)
        if status:
            rows = rows.filter(status=status)
        return self.all(rows.order_by("starts_at", "id")[:500])


class Enrolments(_Rows):
    def find(self, course_id: UUID, person: UUID, statuses: Collection[str]) -> e.Enrolment | None:
        return self.out(m.Enrolment.objects.filter(course_id=course_id, person_id=person,
                                                   status__in=list(statuses)).order_by("-id").first())

    def of(self, place: UUID, *, course: UUID | None = None, session: UUID | None = None,
           person: UUID | None = None, people: Collection[UUID] | None = None, status: str = "") -> list[e.Enrolment]:
        rows = m.Enrolment.objects.filter(container_id=place)
        if course is not None:
            rows = rows.filter(course_id=course)
        if session is not None:
            rows = rows.filter(session_id=session)
        if person is not None:
            rows = rows.filter(person_id=person)
        if people is not None:
            rows = rows.filter(person_id__in=list(people))
        if status:
            rows = rows.filter(status=status)
        return self.all(rows.order_by("id")[:5000])

    def taken(self, session_id: UUID) -> int:
        return m.Enrolment.objects.filter(session_id=session_id, status=e.ENROLLED).count()

    def everywhere(self, person: UUID) -> list[e.Enrolment]:
        return self.all(m.Enrolment.objects.filter(person_id=person).order_by("id"))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.courses = Courses(m.Course, e.Course)
        self.sessions = Sessions(m.Session, e.Session)
        self.enrolments = Enrolments(m.Enrolment, e.Enrolment)
