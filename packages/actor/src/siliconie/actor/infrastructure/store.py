"""The Django store."""
from __future__ import annotations

from collections.abc import Iterable
from contextlib import AbstractContextManager
from dataclasses import fields
from datetime import datetime
from typing import Any
from uuid import UUID

from django.db import IntegrityError, transaction
from django.db.models import Q

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from ..domain.errors import Refused
from . import models as m


def _actor(row: m.Actor) -> e.Actor:
    return e.Actor(**{f.name: getattr(row, f.name) for f in fields(e.Actor)})


def _values(item: Any) -> dict[str, Any]:
    return {f.name: getattr(item, f.name) for f in fields(item) if f.name != "id"}


class Actors:
    def add(self, actor: e.Actor) -> None:
        try:
            with transaction.atomic():
                m.Actor.objects.create(id=actor.id, **_values(actor))
        except IntegrityError:
            raise Refused("actor_exists") from None

    def get(self, actor_id: UUID) -> e.Actor | None:
        row = m.Actor.objects.filter(id=actor_id).first()
        return None if row is None else _actor(row)

    def locked(self, actor_id: UUID) -> e.Actor | None:
        row = m.Actor.objects.select_for_update().filter(id=actor_id).first()
        return None if row is None else _actor(row)

    def many(self, actor_ids: Iterable[UUID]) -> list[e.Actor]:
        return [_actor(r) for r in m.Actor.objects.filter(id__in=list(actor_ids))]

    def save(self, actor: e.Actor) -> None:
        m.Actor.objects.filter(id=actor.id).update(**_values(actor))

    def page(self, before: str | None, limit: int, *, kinds: list[str] | None = None,
             status: str = "") -> list[e.Actor]:
        rows = m.Actor.objects.all()
        if kinds:
            rows = rows.filter(kind__in=kinds)
        if status:
            rows = rows.filter(status=status)
        if before:
            rows = rows.filter(id__lt=before)
        return [_actor(r) for r in rows.order_by("-id")[:limit]]

    def search(self, text: str, limit: int, *, kinds: list[str] | None = None) -> list[e.Actor]:
        rows = m.Actor.objects.filter(status=e.ACTIVE)
        if kinds:
            rows = rows.filter(kind__in=kinds)
        by_handle = list(rows.filter(handle__value__startswith=text).order_by("handle__value")[:limit])
        seen = [r.id for r in by_handle]
        by_name = list(rows.filter(display_name__icontains=text).exclude(id__in=seen)
                       .order_by("display_name", "id")[:limit - len(by_handle)])
        return [_actor(r) for r in by_handle + by_name]

    def ids(self, *, kinds: list[str] | None = None, status: str = "", text: str = "") -> Iterable[UUID]:
        rows = m.Actor.objects.all()
        if kinds:
            rows = rows.filter(kind__in=kinds)
        if status:
            rows = rows.filter(status=status)
        if text:
            rows = rows.filter(Q(display_name__icontains=text) | Q(handle__value__startswith=text.lower()))
        return rows.values_list("id", flat=True)  # not run yet: another package's query may take it as a subquery


class Handles:
    def owner(self, handle: str) -> UUID | None:
        return m.Handle.objects.filter(value=handle).values_list("actor_id", flat=True).first()

    def of(self, actor_id: UUID) -> str | None:
        return m.Handle.objects.filter(actor_id=actor_id).values_list("value", flat=True).first()

    def of_many(self, actor_ids: Iterable[UUID]) -> dict[UUID, str]:
        return dict(m.Handle.objects.filter(actor_id__in=list(actor_ids)).values_list("actor_id", "value"))

    def claim(self, handle: str, actor_id: UUID, at: datetime) -> bool:
        held = self.owner(handle)
        if held is not None:
            return held == actor_id
        try:
            with transaction.atomic():
                m.Handle.objects.filter(actor_id=actor_id).delete()
                m.Handle.objects.create(value=handle, actor_id=actor_id, created_at=at)
        except IntegrityError:  # taken a moment ago
            return False
        return True

    def release(self, actor_id: UUID) -> None:
        m.Handle.objects.filter(actor_id=actor_id).delete()


def _organisation(row: m.Organisation) -> e.Organisation:
    return e.Organisation(id=row.actor_id, represents_kind=row.represents_kind, represents=row.represents)


class Organisations:
    def add(self, org: e.Organisation) -> None:
        try:
            with transaction.atomic():
                m.Organisation.objects.create(actor_id=org.id, represents_kind=org.represents_kind,
                                              represents=org.represents)
        except IntegrityError:
            raise Refused("already_represented") from None

    def get(self, actor_id: UUID) -> e.Organisation | None:
        row = m.Organisation.objects.filter(actor_id=actor_id).first()
        return None if row is None else _organisation(row)

    def many(self, actor_ids: Iterable[UUID]) -> list[e.Organisation]:
        return [_organisation(r) for r in m.Organisation.objects.filter(actor_id__in=list(actor_ids))]

    def find(self, represents_kind: str, represents: str) -> e.Organisation | None:
        if not represents:
            return None
        row = m.Organisation.objects.filter(represents_kind=represents_kind, represents=represents).first()
        return None if row is None else _organisation(row)

    def remove(self, actor_id: UUID) -> None:
        m.Organisation.objects.filter(actor_id=actor_id).delete()


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.actors = Actors()
        self.handles = Handles()
        self.organisations = Organisations()

    def savepoint(self) -> AbstractContextManager[None]:
        return transaction.atomic()
