"""Activities' records in Django."""
from __future__ import annotations

from collections.abc import Collection
from dataclasses import fields
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from django.db.models import Q

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m

NAMES = [f.name for f in fields(e.Activity)]


def _row(a: e.Activity) -> dict[str, Any]:
    out = {k: getattr(a, k) for k in NAMES}
    out["people"] = [str(p) for p in a.people]
    return out


class Activities:
    def _out(self, row: Any) -> e.Activity | None:
        if row is None:
            return None
        found = e.Activity(**{k: getattr(row, k) for k in NAMES})
        found.people = [UUID(str(p)) for p in found.people]
        return found

    def _all(self, rows: Any) -> list[e.Activity]:
        return [self._out(r) for r in rows]

    def get(self, activity_id: UUID) -> e.Activity | None:
        return self._out(m.Activity.objects.filter(id=activity_id).first())

    def locked(self, activity_id: UUID) -> e.Activity | None:
        return self._out(m.Activity.objects.select_for_update().filter(id=activity_id).first())

    def add(self, a: e.Activity) -> None:
        m.Activity.objects.create(**_row(a))

    def save(self, a: e.Activity) -> None:
        values = _row(a)
        values.pop("id")
        m.Activity.objects.filter(id=a.id).update(**values)

    def page(self, place: UUID, after: str | None, limit: int, *, subject_type: str = "", subject_id: str = "",
             owner: UUID | None = None, person: UUID | None = None, kind: str = "",
             statuses: Collection[str] = (), due_before: datetime | None = None,
             due_after: datetime | None = None) -> list[e.Activity]:
        rows = m.Activity.objects.filter(container_id=place)
        if subject_type:
            rows = rows.filter(subject_type=subject_type)
        if subject_id:
            rows = rows.filter(subject_id=subject_id)
        if owner is not None:
            rows = rows.filter(owner_id=owner)
        if person is not None:
            rows = rows.filter(Q(owner_id=person) | Q(people__contains=[str(person)]))
        if kind:
            rows = rows.filter(kind=kind)
        if statuses:
            rows = rows.filter(status__in=list(statuses))
        if due_before is not None:
            rows = rows.filter(due_at__lt=due_before)
        if due_after is not None:
            rows = rows.filter(due_at__gte=due_after)
        if after:
            rows = rows.filter(id__gt=after)
        return self._all(rows.order_by("id")[:limit])

    def of_subject(self, subject_type: str, subject_id: str) -> list[e.Activity]:
        return self._all(m.Activity.objects.filter(subject_type=subject_type, subject_id=subject_id).order_by("id"))

    def counts(self, place: UUID, owner: UUID | None, at: datetime) -> dict[str, int]:
        rows = m.Activity.objects.filter(container_id=place, status=e.OPEN)
        if owner is not None:
            rows = rows.filter(owner_id=owner)
        return {"open": rows.count(), "overdue": rows.filter(due_at__lt=at).count(),
                "due_today": rows.filter(due_at__gte=at, due_at__lt=at + timedelta(days=1)).count()}

    def of_person(self, person: UUID) -> list[e.Activity]:
        wanted = Q(owner_id=person) | Q(created_by=person) | Q(done_by=person) | Q(people__contains=[str(person)])
        return self._all(m.Activity.objects.filter(wanted).order_by("id"))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.activities = Activities()
