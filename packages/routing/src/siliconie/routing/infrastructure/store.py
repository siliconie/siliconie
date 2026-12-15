"""Routing's records in Django."""
from __future__ import annotations

from dataclasses import fields
from uuid import UUID

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m

_TRIP = [f.name for f in fields(e.Trip) if f.name != "stops"]
_STOP = [f.name for f in fields(e.Stop)]


def _stop(r: m.Stop) -> e.Stop:
    return e.Stop(**{k: getattr(r, k) for k in _STOP})


def _trip(r: m.Trip) -> e.Trip:
    return e.Trip(**{k: getattr(r, k) for k in _TRIP},
                  stops=[_stop(s) for s in m.Stop.objects.filter(trip_id=r.id).order_by("position")])


class Trips:
    def get(self, trip_id: UUID) -> e.Trip | None:
        r = m.Trip.objects.filter(id=trip_id).first()
        return _trip(r) if r else None

    def locked(self, trip_id: UUID) -> e.Trip | None:
        r = m.Trip.objects.select_for_update().filter(id=trip_id).first()
        return _trip(r) if r else None

    def _stops(self, item: e.Trip) -> None:
        m.Stop.objects.filter(trip_id=item.id).exclude(id__in=[s.id for s in item.stops]).delete()
        for s in item.stops:
            m.Stop.objects.update_or_create(id=s.id, defaults={k: getattr(s, k) for k in _STOP if k != "id"})

    def add(self, item: e.Trip) -> None:
        m.Trip.objects.create(**{k: getattr(item, k) for k in _TRIP})
        self._stops(item)

    def save(self, item: e.Trip) -> None:
        m.Trip.objects.filter(id=item.id).update(**{k: getattr(item, k) for k in _TRIP if k != "id"})
        self._stops(item)

    def page(self, container_id: UUID, status: str, after: str | None, limit: int) -> list[e.Trip]:
        rows = m.Trip.objects.filter(container_id=container_id)
        if status:
            rows = rows.filter(status=status)
        if after:
            rows = rows.filter(id__lt=after)
        return [_trip(r) for r in rows.order_by("-id")[:limit]]

    def of_crew(self, crew_ids: list[UUID]) -> list[e.Trip]:
        rows = m.Trip.objects.filter(crew_id__in=crew_ids).exclude(status__in=e.OVER)
        return [_trip(r) for r in rows.order_by("planned_for", "created_at")]

    def with_subject(self, container_id: UUID, subject_type: str, subject_id: str) -> list[e.Trip]:
        ids = (m.Stop.objects.filter(trip__container_id=container_id, subject_type=subject_type,
                                     subject_ids__contains=[subject_id])
               .exclude(trip__status__in=e.OVER).values_list("trip_id", flat=True).distinct())
        return [_trip(r) for r in m.Trip.objects.filter(id__in=list(ids)).order_by("created_at")]


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.trips = Trips()
