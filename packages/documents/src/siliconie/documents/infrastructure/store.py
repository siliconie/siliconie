"""Documents' records in Django."""
from __future__ import annotations

from dataclasses import fields
from uuid import UUID

from django.db import connection

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m

_FIELDS = [f.name for f in fields(e.Document)]


def _document(r: m.Document) -> e.Document:
    return e.Document(**{k: getattr(r, k) for k in _FIELDS})


class Documents:
    def get(self, document_id: UUID) -> e.Document | None:
        r = m.Document.objects.filter(id=document_id).first()
        return _document(r) if r else None

    def add(self, item: e.Document) -> None:
        m.Document.objects.create(**{k: getattr(item, k) for k in _FIELDS})

    def save(self, item: e.Document) -> None:
        m.Document.objects.filter(id=item.id).update(voided_at=item.voided_at, void_reason=item.void_reason)

    def about(self, container_id: UUID | None, subject_type: str, subject_id: str) -> list[e.Document]:
        rows = m.Document.objects.filter(subject_type=subject_type, subject_id=subject_id)
        if container_id is not None:
            rows = rows.filter(container_id=container_id)
        return [_document(r) for r in rows.order_by("issued_at", "id")]

    def page(self, container_id: UUID, kind: str, after: str | None, limit: int) -> list[e.Document]:
        rows = m.Document.objects.filter(container_id=container_id)
        if kind:
            rows = rows.filter(kind=kind)
        if after:
            rows = rows.filter(id__lt=after)
        return [_document(r) for r in rows.order_by("-id")[:limit]]


class Sequences:
    def next(self, container_id: UUID, prefix: str, year: int) -> int:
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO documents_sequence (container_id, prefix, year, last) VALUES (%s, %s, %s, 1) "
                "ON CONFLICT (container_id, prefix, year) DO UPDATE SET last = documents_sequence.last + 1 "
                "RETURNING last", [container_id, prefix, year])
            return cursor.fetchone()[0]


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.documents = Documents()
        self.sequences = Sequences()
