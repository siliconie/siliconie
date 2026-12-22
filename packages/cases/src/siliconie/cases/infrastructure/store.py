"""Cases' records in Django."""
from __future__ import annotations

from collections.abc import Collection
from dataclasses import fields
from typing import Any
from uuid import UUID

from django.db.models import F, Q
from django.utils import timezone

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m

CASE = [f.name for f in fields(e.Case)]
NOTE = [f.name for f in fields(e.Note)]


class Cases:
    def _out(self, row: Any) -> e.Case | None:
        return e.Case(**{k: getattr(row, k) for k in CASE}) if row is not None else None

    def _all(self, rows: Any) -> list[e.Case]:
        return [self._out(r) for r in rows]

    def get(self, case_id: UUID) -> e.Case | None:
        return self._out(m.Case.objects.filter(id=case_id).first())

    def locked(self, case_id: UUID) -> e.Case | None:
        return self._out(m.Case.objects.select_for_update().filter(id=case_id).first())

    def by_number(self, place: UUID, number: int) -> e.Case | None:
        return self._out(m.Case.objects.filter(container_id=place, number=number).first())

    def add(self, c: e.Case) -> None:
        m.Case.objects.create(**{k: getattr(c, k) for k in CASE})

    def save(self, c: e.Case) -> None:
        m.Case.objects.filter(id=c.id).update(**{k: getattr(c, k) for k in CASE if k != "id"})

    def next_number(self, place: UUID) -> int:
        m.Sequence.objects.get_or_create(container_id=place)
        m.Sequence.objects.filter(container_id=place).update(last=F("last") + 1)
        return m.Sequence.objects.select_for_update().get(container_id=place).last

    def _seen(self, rows: Any, seen_by: UUID | None) -> Any:
        if seen_by is None:
            return rows
        return rows.filter(Q(confidential=False) | Q(assignee_id=seen_by) | Q(raised_by=seen_by))

    def page(self, place: UUID, after: str | None, limit: int, *, statuses: Collection[str] = (),
             priority: str = "", category: str = "", assignee: UUID | None = None, unassigned: bool = False,
             raised_by: UUID | None = None, subject_type: str = "", subject_id: str = "", missed: bool = False,
             text: str = "", seen_by: UUID | None = None) -> list[e.Case]:
        rows = self._seen(m.Case.objects.filter(container_id=place), seen_by)
        if statuses:
            rows = rows.filter(status__in=list(statuses))
        if priority:
            rows = rows.filter(priority=priority)
        if category:
            rows = rows.filter(category=category)
        if assignee is not None:
            rows = rows.filter(assignee_id=assignee)
        if unassigned:
            rows = rows.filter(assignee_id__isnull=True)
        if raised_by is not None:
            rows = rows.filter(raised_by=raised_by)
        if subject_type:
            rows = rows.filter(subject_type=subject_type, subject_id=subject_id)
        if missed:
            rows = rows.filter(Q(respond_missed_at__isnull=False) | Q(resolve_missed_at__isnull=False))
        if text:
            wanted = Q(title__icontains=text)
            if text.lstrip("#").isdigit():
                wanted |= Q(number=int(text.lstrip("#")))
            rows = rows.filter(wanted)
        if after:
            rows = rows.filter(id__gt=after)
        return self._all(rows.order_by("id")[:limit])

    def raised_by(self, person: UUID, place: UUID | None, after: str | None, limit: int) -> list[e.Case]:
        rows = m.Case.objects.filter(raised_by=person)
        if place is not None:
            rows = rows.filter(container_id=place)
        if after:
            rows = rows.filter(id__gt=after)
        return self._all(rows.order_by("id")[:limit])

    def of_subject(self, subject_type: str, subject_id: str) -> list[e.Case]:
        return self._all(m.Case.objects.filter(subject_type=subject_type, subject_id=subject_id).order_by("id"))

    def counts(self, place: UUID, seen_by: UUID | None) -> dict[str, int]:
        rows = self._seen(m.Case.objects.filter(container_id=place), seen_by).exclude(status__in=e.DONE)
        at = timezone.now()
        return {"open": rows.count(), "unassigned": rows.filter(assignee_id__isnull=True).count(),
                "urgent": rows.filter(priority=e.URGENT).count(),
                "late": rows.filter(Q(resolve_by__lt=at) | Q(responded_at__isnull=True, respond_by__lt=at)).count()}

    def of_person(self, person: UUID) -> list[e.Case]:
        wanted = Q(raised_by=person) | Q(assignee_id=person) | Q(created_by=person)
        return self._all(m.Case.objects.filter(wanted).order_by("id"))


class Notes:
    def _out(self, row: Any) -> e.Note:
        return e.Note(**{k: getattr(row, "case_id" if k == "case_id" else k) for k in NOTE})

    def of(self, case_id: UUID) -> list[e.Note]:
        return [self._out(r) for r in m.Note.objects.filter(case_id=case_id).order_by("created_at", "id")]

    def add(self, n: e.Note) -> None:
        m.Note.objects.create(**{k: getattr(n, k) for k in NOTE})

    def by(self, person: UUID) -> list[e.Note]:
        return [self._out(r) for r in m.Note.objects.filter(author_id=person).order_by("id")]

    def save(self, n: e.Note) -> None:
        m.Note.objects.filter(id=n.id).update(author_id=n.author_id, text=n.text)


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.cases = Cases()
        self.notes = Notes()
