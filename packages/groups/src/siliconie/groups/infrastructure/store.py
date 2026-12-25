"""Groups' records in Django, and the place's members from the container package."""
from __future__ import annotations

from dataclasses import fields
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import plugin

from ..application.ports import People, Store
from ..domain import entities as e
from . import models as m


def _out(entity: Any, row: Any) -> Any:
    return entity(**{f.name: getattr(row, f.name) for f in fields(entity)}) if row is not None else None


def _values(item: Any) -> dict[str, Any]:
    return {f.name: getattr(item, f.name) for f in fields(item)}


class _Rows:
    model: Any
    entity: Any

    def get(self, key: UUID) -> Any:
        return _out(self.entity, self.model.objects.filter(id=key).first())

    def add(self, item: Any) -> None:
        self.model.objects.create(**_values(item))

    def save(self, item: Any) -> None:
        values = _values(item)
        values.pop("id")
        self.model.objects.filter(id=item.id).update(**values)


class Groups(_Rows):
    model, entity = m.Group, e.Group

    def of(self, place: UUID) -> list[e.Group]:
        return [_out(e.Group, x) for x in m.Group.objects.filter(container_id=place).order_by("name", "id")[:1000]]


class Members(_Rows):
    model, entity = m.Member, e.Member

    def of(self, group: UUID, *, status: str = "") -> list[e.Member]:
        rows = m.Member.objects.filter(group_id=group)
        if status:
            rows = rows.filter(status=status)
        return [_out(e.Member, x) for x in rows.order_by("joined_on", "id")[:e.MOST_MEMBERS]]

    def one(self, group: UUID, person: UUID) -> e.Member | None:
        return _out(e.Member, m.Member.objects.filter(group_id=group, person_id=person).first())

    def of_person(self, place: UUID, person: UUID) -> list[e.Member]:
        return [_out(e.Member, x) for x in m.Member.objects.filter(container_id=place, person_id=person)]


class Meetings(_Rows):
    model, entity = m.Meeting, e.Meeting

    def of(self, group: UUID, *, limit: int = 200) -> list[e.Meeting]:
        rows = m.Meeting.objects.filter(group_id=group).order_by("-held_on", "-created_at")[:limit]
        return [_out(e.Meeting, x) for x in rows]


class Attendances:
    def of(self, meeting: UUID) -> list[e.Attendance]:
        return [_out(e.Attendance, x) for x in m.Attendance.objects.filter(meeting_id=meeting)]

    def of_many(self, meetings: list[UUID]) -> list[e.Attendance]:
        return [_out(e.Attendance, x) for x in m.Attendance.objects.filter(meeting_id__in=meetings)]

    def replace(self, meeting: UUID, items: list[e.Attendance]) -> None:
        m.Attendance.objects.filter(meeting_id=meeting).delete()
        m.Attendance.objects.bulk_create([m.Attendance(**_values(x)) for x in items])


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.groups = Groups()
        self.members = Members()
        self.meetings = Meetings()
        self.attendances = Attendances()


@plugin("container", default=True)
class PlaceMembers(People):
    def in_place(self, place: UUID, person: UUID) -> bool:
        return containers.is_member(person, place)
