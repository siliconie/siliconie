"""Tracking's records in Django."""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


def _milestone(r: m.Milestone) -> e.Milestone:
    return e.Milestone(id=r.id, subject_type=r.subject_type, subject_id=r.subject_id, container_id=r.container_id,
                       code=r.code, note=r.note, by=r.by, at=r.at, lat=r.lat, lng=r.lng)


def _position(r: m.Position) -> e.Position:
    return e.Position(id=r.id, subject_type=r.subject_type, subject_id=r.subject_id, container_id=r.container_id,
                      lat=r.lat, lng=r.lng, by=r.by, accuracy_m=r.accuracy_m, at=r.at)


class Milestones:
    def add(self, item: e.Milestone) -> None:
        m.Milestone.objects.create(id=item.id, subject_type=item.subject_type, subject_id=item.subject_id,
                                   container_id=item.container_id, code=item.code, note=item.note, by=item.by,
                                   at=item.at, lat=item.lat, lng=item.lng)

    def of(self, subject_type: str, subject_id: str) -> list[e.Milestone]:
        rows = m.Milestone.objects.filter(subject_type=subject_type, subject_id=subject_id).order_by("at", "id")
        return [_milestone(r) for r in rows]

    def forget_person(self, person: UUID) -> int:
        return m.Milestone.objects.filter(by=person).update(by=None)


class Positions:
    def add(self, item: e.Position) -> None:
        m.Position.objects.create(id=item.id, subject_type=item.subject_type, subject_id=item.subject_id,
                                  container_id=item.container_id, lat=item.lat, lng=item.lng, by=item.by,
                                  accuracy_m=item.accuracy_m, at=item.at)

    def _of(self, subject_type: str, subject_id: str):
        return m.Position.objects.filter(subject_type=subject_type, subject_id=subject_id)

    def latest(self, subject_type: str, subject_id: str) -> e.Position | None:
        r = self._of(subject_type, subject_id).order_by("-at", "-id").first()
        return _position(r) if r else None

    def trail(self, subject_type: str, subject_id: str, limit: int) -> list[e.Position]:
        rows = list(self._of(subject_type, subject_id).order_by("-at", "-id")[:limit])
        return [_position(r) for r in reversed(rows)]

    def prune(self, subject_type: str, subject_id: str, before: datetime) -> int:
        return self._of(subject_type, subject_id).filter(at__lt=before).delete()[0]

    def by_person(self, person: UUID) -> list[e.Position]:
        return [_position(r) for r in m.Position.objects.filter(by=person).order_by("at")]

    def remove_person(self, person: UUID) -> int:
        return m.Position.objects.filter(by=person).delete()[0]


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.milestones = Milestones()
        self.positions = Positions()
