"""Ballots' records in Django."""
from __future__ import annotations

import random
import uuid
from collections.abc import Collection
from dataclasses import fields
from datetime import datetime
from typing import Any
from uuid import UUID

from django.db.models import Count

from siliconie.kernel import new_id, plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


class _Rows:
    def __init__(self, model: Any, entity: Any) -> None:
        self.model, self.entity = model, entity
        self.names = [f.name for f in fields(entity)]

    def out(self, row: Any) -> Any:
        return self.entity(**{k: getattr(row, k) for k in self.names}) if row is not None else None

    def all(self, rows: Any) -> list[Any]:
        return [self.out(r) for r in rows]

    def values(self, item: Any) -> dict[str, Any]:
        return {k: getattr(item, k) for k in self.names}

    def get(self, key: UUID) -> Any:
        return self.out(self.model.objects.filter(id=key).first())

    def locked(self, key: UUID) -> Any:
        return self.out(self.model.objects.select_for_update().filter(id=key).first())

    def add(self, item: Any) -> None:
        self.model.objects.create(**self.values(item))

    def save(self, item: Any) -> None:
        values = self.values(item)
        values.pop("id")
        self.model.objects.filter(id=item.id).update(**values)


class Ballots(_Rows):
    def page(self, place: UUID, after: str | None, limit: int, *, statuses: Collection[str] = (),
             ids: Collection[UUID] | None = None) -> list[e.Ballot]:
        rows = m.Ballot.objects.filter(container_id=place)
        if statuses:
            rows = rows.filter(status__in=list(statuses))
        if ids is not None:
            rows = rows.filter(id__in=list(ids))
        if after:
            rows = rows.filter(id__lt=after)
        return self.all(rows.order_by("-id")[:limit])


class Options(_Rows):
    def of(self, ballot_id: UUID) -> list[e.Option]:
        return self.all(m.Option.objects.filter(ballot_id=ballot_id).order_by("position", "id"))

    def replace(self, ballot_id: UUID, options: list[e.Option]) -> None:
        m.Option.objects.filter(ballot_id=ballot_id).delete()
        m.Option.objects.bulk_create([m.Option(**self.values(o)) for o in options])


class Electors(_Rows):
    def of(self, ballot_id: UUID, person_id: UUID) -> e.Elector | None:
        return self.out(m.Elector.objects.filter(ballot_id=ballot_id, person_id=person_id).first())

    def locked(self, ballot_id: UUID, person_id: UUID) -> e.Elector | None:
        return self.out(m.Elector.objects.select_for_update().filter(ballot_id=ballot_id, person_id=person_id).first())

    def listed(self, ballot_id: UUID) -> list[UUID]:
        return list(m.Elector.objects.filter(ballot_id=ballot_id, listed=True).values_list("person_id", flat=True))

    def page(self, ballot_id: UUID, after: str | None, limit: int, *, voted: bool | None = None) -> list[e.Elector]:
        rows = m.Elector.objects.filter(ballot_id=ballot_id)
        if voted is not None:
            rows = rows.filter(voted_at__isnull=not voted)
        if after:
            rows = rows.filter(id__lt=after)
        return self.all(rows.order_by("-id")[:limit])

    def waiting(self, ballot_id: UUID) -> list[UUID]:
        return list(m.Elector.objects.filter(ballot_id=ballot_id, voted_at=None).values_list("person_id", flat=True))

    def counts(self, ballot_id: UUID) -> tuple[int, int]:
        rows = m.Elector.objects.filter(ballot_id=ballot_id)
        return rows.count(), rows.exclude(voted_at=None).count()

    def ballots_of(self, person_id: UUID, place: UUID | None = None) -> list[UUID]:
        rows = m.Elector.objects.filter(person_id=person_id)
        if place is not None:
            rows = rows.filter(ballot__container_id=place)
        return list(rows.values_list("ballot_id", flat=True))

    def everywhere(self, person_id: UUID) -> list[e.Elector]:
        return self.all(m.Elector.objects.filter(person_id=person_id).order_by("id"))

    def set_listed(self, ballot_id: UUID, people: Collection[UUID]) -> None:
        m.Elector.objects.filter(ballot_id=ballot_id, listed=True).delete()
        m.Elector.objects.bulk_create([m.Elector(id=new_id(), ballot_id=ballot_id, person_id=p, listed=True)
                                       for p in people])

    def fill(self, ballot_id: UUID, people: Collection[UUID]) -> None:
        have = set(m.Elector.objects.filter(ballot_id=ballot_id).values_list("person_id", flat=True))
        m.Elector.objects.bulk_create([m.Elector(id=new_id(), ballot_id=ballot_id, person_id=p)
                                       for p in people if p not in have])

    def voted(self, elector: e.Elector, at: datetime) -> None:
        m.Elector.objects.filter(id=elector.id).update(voted_at=at)


class Choices:
    def tally(self, ballot_id: UUID) -> dict[UUID, int]:
        return {r["option_id"]: r["n"] for r in
                m.Choice.objects.filter(ballot_id=ballot_id).values("option_id").annotate(n=Count("id"))}

    def mine(self, ballot_id: UUID, person_id: UUID) -> list[UUID]:
        return list(m.Choice.objects.filter(ballot_id=ballot_id, person_id=person_id).values_list("option_id",
                                                                                                    flat=True))

    def put(self, ballot_id: UUID, person_id: UUID | None, options: Collection[UUID]) -> None:
        picked = list(options)
        random.shuffle(picked)
        m.Choice.objects.bulk_create([m.Choice(id=uuid.uuid4(), ballot_id=ballot_id, option_id=o, person_id=person_id)
                                      for o in picked])

    def clear(self, ballot_id: UUID, person_id: UUID) -> None:
        m.Choice.objects.filter(ballot_id=ballot_id, person_id=person_id).delete()

    def of_person(self, person_id: UUID) -> list[e.Choice]:
        return [e.Choice(id=r.id, ballot_id=r.ballot_id, option_id=r.option_id, person_id=r.person_id)
                for r in m.Choice.objects.filter(person_id=person_id).order_by("id")]

    def forget(self, person_id: UUID) -> int:
        return m.Choice.objects.filter(person_id=person_id).update(person_id=None)


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.ballots = Ballots(m.Ballot, e.Ballot)
        self.options = Options(m.Option, e.Option)
        self.electors = Electors(m.Elector, e.Elector)
        self.choices = Choices()
