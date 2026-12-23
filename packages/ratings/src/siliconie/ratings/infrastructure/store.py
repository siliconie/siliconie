"""Ratings' records in Django."""
from __future__ import annotations

from dataclasses import fields
from uuid import UUID

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m

NAMES = [f.name for f in fields(e.Rating)]


def _out(row: m.Rating | None) -> e.Rating | None:
    return None if row is None else e.Rating(**{k: getattr(row, k) for k in NAMES})


class Ratings:
    def get(self, key: UUID) -> e.Rating | None:
        return _out(m.Rating.objects.filter(id=key).first())

    def of_person(self, type_: str, subject: str, person: UUID) -> e.Rating | None:
        return _out(m.Rating.objects.filter(type=type_, subject_id=subject, person_id=person).first())

    def add(self, x: e.Rating) -> None:
        m.Rating.objects.create(**{k: getattr(x, k) for k in NAMES})

    def save(self, x: e.Rating) -> None:
        m.Rating.objects.filter(id=x.id).update(**{k: getattr(x, k) for k in NAMES if k != "id"})

    def delete(self, key: UUID) -> None:
        m.Rating.objects.filter(id=key).delete()

    def of_subject(self, type_: str, subject: str) -> list[e.Rating]:
        return [_out(r) for r in m.Rating.objects.filter(type=type_, subject_id=subject)]

    def page(self, place: UUID | None, type_: str, subject: str, after: str | None, limit: int, *,
             shown_only: bool = False, person: UUID | None = None) -> list[e.Rating]:
        rows = m.Rating.objects.all()
        if place:
            rows = rows.filter(container_id=place)
        if type_:
            rows = rows.filter(type=type_)
        if subject:
            rows = rows.filter(subject_id=subject)
        if shown_only:
            rows = rows.filter(hidden=False)
        if person:
            rows = rows.filter(person_id=person)
        if after:
            rows = rows.filter(id__lt=after)
        return [_out(r) for r in rows.order_by("-id")[:limit]]

    def everywhere(self, person: UUID) -> list[e.Rating]:
        return [_out(r) for r in m.Rating.objects.filter(person_id=person).order_by("id")]


@plugin("django", default=True)
class DjangoStore(Store):
    label = "Django"

    def __init__(self) -> None:
        self.ratings = Ratings()
