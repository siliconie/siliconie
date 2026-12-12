"""The Django store: form's repositories on its own container-scoped tables. Records cross into the application as
the domain's dataclasses, whose field names are the models' column names."""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from dataclasses import fields
from typing import Any
from uuid import UUID

from django.db.models import Count, Q

from siliconie.kernel import plugin, visible

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


class _Repository:
    model: Any
    entity: Any

    def _record(self, row: Any) -> Any:
        return self.entity(**{f.name: getattr(row, f.name) for f in fields(self.entity)})

    def _one(self, rows: Any) -> Any:
        row = rows.first()
        return None if row is None else self._record(row)

    def _all(self, rows: Any) -> list[Any]:
        return [self._record(row) for row in rows]

    @staticmethod
    def _values(record: Any) -> dict[str, Any]:
        return {f.name: getattr(record, f.name) for f in fields(record) if f.name not in ("id", "container_id")}

    def add(self, record: Any) -> None:
        self.model.objects.create(id=record.id, **self._values(record))

    def save(self, record: Any) -> None:
        self.model.objects.filter(id=record.id).update(**self._values(record))


class Forms(_Repository):
    model, entity = m.Form, e.Form

    def home(self, form_id: UUID) -> UUID | None:
        return m.Form.across.filter(id=form_id).values_list("container_id", flat=True).first()

    def get(self, form_id: UUID, *, lock: bool = False) -> e.Form | None:
        rows = m.Form.objects.filter(id=form_id)
        return self._one(rows.select_for_update() if lock else rows)

    def page(self, ctx: Any, permission: str, after: str | None, limit: int, *, status: str = "",
             text: str = "") -> list[e.Form]:
        rows = visible(ctx, permission, m.Form.objects.all())
        rows = rows.filter(status=status) if status else rows.exclude(status=e.ARCHIVED)
        if text:
            rows = rows.filter(Q(title__icontains=text) | Q(description__icontains=text))
        if after:
            rows = rows.filter(id__lt=after)
        return self._all(rows.order_by("-id")[:limit])

    def count_by(self, person: UUID) -> int:
        return m.Form.objects.filter(created_by=person).count()

    def made_by(self, person: UUID) -> list[e.Form]:
        return self._all(m.Form.objects.filter(created_by=person).order_by("id"))


class Versions(_Repository):
    model, entity = m.Version, e.Version

    def get(self, form_id: UUID, number: int) -> e.Version | None:
        return self._one(m.Version.objects.filter(form_id=form_id, number=number))

    def of(self, form_id: UUID) -> list[e.Version]:
        return self._all(m.Version.objects.filter(form_id=form_id).order_by("-number"))


class Responses(_Repository):
    model, entity = m.Response, e.Response

    def _of(self, form_id: UUID, version: int | None) -> Any:
        rows = m.Response.objects.filter(form_id=form_id)
        return rows if version is None else rows.filter(version=version)

    def get(self, form_id: UUID, response_id: UUID) -> e.Response | None:
        return self._one(m.Response.objects.filter(form_id=form_id, id=response_id))

    def by(self, form_id: UUID, respondent: UUID) -> e.Response | None:
        return self._one(m.Response.objects.filter(form_id=form_id, respondent_id=respondent).order_by("id"))

    def home(self, response_id: UUID) -> tuple[UUID, UUID] | None:
        found = m.Response.across.filter(id=response_id).values_list("form_id", "container_id").first()
        return None if found is None else (found[0], found[1])

    def find(self, response_id: UUID) -> e.Response | None:
        return self._one(m.Response.objects.filter(id=response_id))

    def latest(self, form_id: UUID, respondent: UUID) -> e.Response | None:
        return self._one(m.Response.objects.filter(form_id=form_id, respondent_id=respondent).order_by("-id"))

    def delete(self, form_id: UUID, response_id: UUID) -> bool:
        gone, _ = m.Response.objects.filter(form_id=form_id, id=response_id).delete()
        return gone > 0

    def page(self, form_id: UUID, after: str | None, limit: int, *, version: int | None = None) -> list[e.Response]:
        rows = self._of(form_id, version)
        if after:
            rows = rows.filter(id__lt=after)
        return self._all(rows.order_by("-id")[:limit])

    def all(self, form_id: UUID, *, version: int | None = None) -> Iterator[e.Response]:
        for row in self._of(form_id, version).order_by("id").iterator(chunk_size=2000):
            yield self._record(row)

    def counts(self, form_id: UUID) -> dict[int, int]:
        rows = m.Response.objects.filter(form_id=form_id).values("version").annotate(n=Count("id"))
        return {r["version"]: r["n"] for r in rows}

    def of_person(self, person: UUID) -> list[e.Response]:
        return self._all(m.Response.objects.filter(respondent_id=person).order_by("id"))

    def erase_person(self, person: UUID) -> dict[UUID, int]:
        rows = m.Response.objects.filter(respondent_id=person)
        lost = Counter(rows.values_list("form_id", flat=True))
        rows.delete()
        return dict(lost)


@plugin("django", default=True)
class DjangoStore(Store):
    """Forms on PostgreSQL, through the Django ORM."""

    def __init__(self) -> None:
        self.forms = Forms()
        self.versions = Versions()
        self.responses = Responses()
