"""Search's index in Django."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import fields
from uuid import UUID

from django.db import transaction
from django.db.models import Count, Q

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m

NAMES = [f.name for f in fields(e.Document)]


def _out(row: m.Document) -> e.Document:
    return e.Document(**{k: getattr(row, k) for k in NAMES})


class Documents:
    def put(self, x: e.Document) -> None:
        values = {k: getattr(x, k) for k in NAMES if k not in ("id", "type", "source_id")}
        m.Document.objects.update_or_create(type=x.type, source_id=x.source_id, defaults=values,
                                            create_defaults={"id": x.id, **values})

    def remove(self, type_: str, source_id: str) -> int:
        return m.Document.objects.filter(type=type_, source_id=source_id).delete()[0]

    def replace(self, place: UUID, type_: str, docs: Iterable[e.Document]) -> int:
        rows = [m.Document(**{k: getattr(d, k) for k in NAMES}) for d in docs]
        with transaction.atomic():
            m.Document.objects.filter(container_id=place, type=type_).delete()
            m.Document.objects.filter(type=type_, source_id__in=[r.source_id for r in rows]).delete()
            m.Document.objects.bulk_create(rows, batch_size=500)
        return len(rows)

    def matching(self, place: UUID, terms: list[str], types: list[str], public_only: bool,
                 limit: int) -> list[e.Document]:
        rows = m.Document.objects.filter(container_id=place)
        if types:
            rows = rows.filter(type__in=types)
        if public_only:
            rows = rows.filter(public=True)
        for t in terms:
            rows = rows.filter(Q(title__icontains=t) | Q(snippet__icontains=t) | Q(body__icontains=t))
        return [_out(r) for r in rows.order_by("-indexed_at")[:limit]]

    def counts(self, place: UUID) -> dict[str, int]:
        return {r["type"]: r["n"] for r in m.Document.objects.filter(container_id=place).values("type")
                .annotate(n=Count("id")).order_by("type")}


@plugin("django", default=True)
class DjangoStore(Store):
    label = "Django"

    def __init__(self) -> None:
        self.documents = Documents()
