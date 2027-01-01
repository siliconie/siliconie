"""Marking's records in Django."""
from __future__ import annotations

from dataclasses import fields
from datetime import datetime
from typing import Any
from uuid import UUID

from django.db.models import Count, Q

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


def _to(cls: Any, row: Any) -> Any:
    return cls(**{f.name: getattr(row, f.name) for f in fields(cls)}) if row is not None else None


def _values(item: Any) -> dict[str, Any]:
    return {f.name: getattr(item, f.name) for f in fields(item)}


class Exams:
    def get(self, key: UUID) -> e.Exam | None:
        return _to(e.Exam, m.Exam.objects.filter(id=key).first())

    def add(self, item: e.Exam) -> None:
        m.Exam.objects.create(**_values(item))

    def save(self, item: e.Exam) -> None:
        values = _values(item)
        values.pop("id")
        m.Exam.objects.filter(id=item.id).update(**values)

    def of(self, place: UUID, examiner: UUID | None, *, removed: bool = False) -> list[e.Exam]:
        rows = m.Exam.objects.filter(container_id=place, removed_at__isnull=not removed)
        if examiner is not None:
            rows = rows.filter(examiner=examiner)
        return [_to(e.Exam, x) for x in rows.order_by("-created_at", "id")[:500]]

    def delete(self, key: UUID) -> None:
        m.Exam.objects.filter(id=key).delete()


class Candidates:
    def add(self, item: e.Candidate) -> None:
        m.Candidate.objects.create(**_values(item))

    def get(self, key: UUID) -> e.Candidate | None:
        return _to(e.Candidate, m.Candidate.objects.filter(id=key).first())

    def of(self, exam: UUID) -> list[e.Candidate]:
        return [_to(e.Candidate, x) for x in m.Candidate.objects.filter(exam_id=exam).order_by("exam_number")]

    def save(self, item: e.Candidate) -> None:
        values = _values(item)
        values.pop("id")
        m.Candidate.objects.filter(id=item.id).update(**values)

    def by_number(self, exam: UUID, number: str) -> e.Candidate | None:
        return _to(e.Candidate, m.Candidate.objects.filter(exam_id=exam, exam_number=number).first())

    def delete(self, key: UUID) -> None:
        m.Candidate.objects.filter(id=key).delete()


class Scripts:
    def get(self, key: UUID) -> e.Script | None:
        return _to(e.Script, m.Script.objects.filter(id=key).first())

    def locked(self, key: UUID) -> e.Script | None:
        return _to(e.Script, m.Script.objects.select_for_update().filter(id=key).first())

    def add(self, item: e.Script) -> None:
        m.Script.objects.create(**_values(item))

    def save(self, item: e.Script) -> None:
        values = _values(item)
        values.pop("id")
        m.Script.objects.filter(id=item.id).update(**values)

    def of(self, exam: UUID, *, removed: bool = False) -> list[e.Script]:
        rows = m.Script.objects.filter(exam_id=exam, removed_at__isnull=not removed)
        return [_to(e.Script, x) for x in rows.order_by("created_at", "id")[:5000]]

    def counts(self, place: UUID, since: datetime | None) -> list[dict]:
        rows = m.Script.objects.filter(container_id=place, removed_at__isnull=True)
        if since is not None:
            rows = rows.filter(created_at__gte=since)
        exams = dict(m.Exam.objects.filter(container_id=place, removed_at__isnull=True).values_list("id", "examiner"))
        out: dict[Any, dict] = {}
        for x in rows.values("exam_id").annotate(scripts=Count("id"), final=Count("id", filter=Q(status="final"))):
            who = exams.get(x["exam_id"])
            if who is None:
                continue
            row = out.setdefault(who, {"examiner": who, "exams": 0, "scripts": 0, "final": 0})
            row["exams"] += 1
            row["scripts"] += x["scripts"]
            row["final"] += x["final"]
        return sorted(out.values(), key=lambda r: -r["scripts"])

    def delete(self, key: UUID) -> None:
        m.Script.objects.filter(id=key).delete()


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.exams = Exams()
        self.candidates = Candidates()
        self.scripts = Scripts()
