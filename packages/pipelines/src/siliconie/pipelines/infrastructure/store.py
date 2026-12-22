"""Pipelines' records in Django."""
from __future__ import annotations

from dataclasses import fields
from typing import Any
from uuid import UUID

from django.db.models import Max, Min, Q

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


class _Rows:
    def __init__(self, model: Any, entity: Any, keys: dict[str, str] | None = None) -> None:
        self.model, self.entity = model, entity
        self.names = [f.name for f in fields(entity)]
        self.keys = keys or {}  # entity field -> model column, for foreign keys

    def out(self, row: Any) -> Any:
        return self.entity(**{k: getattr(row, self.keys.get(k, k)) for k in self.names}) if row is not None else None

    def all(self, rows: Any) -> list[Any]:
        return [self.out(r) for r in rows]

    def values(self, item: Any) -> dict[str, Any]:
        return {self.keys.get(k, k): getattr(item, k) for k in self.names}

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


class Pipelines(_Rows):
    def of(self, place: UUID, *, archived: bool = False, purpose: str = "") -> list[e.Pipeline]:
        rows = m.Pipeline.objects.filter(container_id=place, archived=archived)
        if purpose:
            rows = rows.filter(purpose=purpose)
        return self.all(rows.order_by("name", "id"))


class Stages(_Rows):
    def of(self, pipeline_id: UUID) -> list[e.Stage]:
        return self.all(m.Stage.objects.filter(pipeline_id=pipeline_id).order_by("position", "id"))

    def remove(self, stage_id: UUID) -> None:
        m.Stage.objects.filter(id=stage_id).delete()


class Cards(_Rows):
    def page(self, pipeline_id: UUID, after: str | None, limit: int, *, stage: UUID | None = None,
             status: str = "", owner: UUID | None = None, subject_type: str = "", subject_id: str = "",
             text: str = "") -> list[e.Card]:
        rows = m.Card.objects.filter(pipeline_id=pipeline_id)
        if stage is not None:
            rows = rows.filter(stage_id=stage)
        if status:
            rows = rows.filter(status=status)
        if owner is not None:
            rows = rows.filter(owner_id=owner)
        if subject_type:
            rows = rows.filter(subject_type=subject_type, subject_id=subject_id)
        if text:
            rows = rows.filter(title__icontains=text)
        if after:
            rows = rows.filter(id__gt=after)
        return self.all(rows.order_by("id")[:limit])

    def of_stage(self, stage_id: UUID, limit: int = 500) -> list[e.Card]:
        return self.all(m.Card.objects.filter(stage_id=stage_id).order_by("rank", "id")[:limit])

    def in_pipeline(self, pipeline_id: UUID) -> list[e.Card]:
        return self.all(m.Card.objects.filter(pipeline_id=pipeline_id).order_by("id"))

    def count_in(self, stage_id: UUID) -> int:
        return m.Card.objects.filter(stage_id=stage_id).count()

    def edge_rank(self, stage_id: UUID, *, top: bool) -> float | None:
        found = m.Card.objects.filter(stage_id=stage_id).aggregate(edge=Min("rank") if top else Max("rank"))
        return found["edge"]

    def of_subject(self, subject_type: str, subject_id: str) -> list[e.Card]:
        return self.all(m.Card.objects.filter(subject_type=subject_type, subject_id=subject_id).order_by("id"))

    def of_person(self, person: UUID) -> list[e.Card]:
        return self.all(m.Card.objects.filter(Q(owner_id=person) | Q(created_by=person)).order_by("id"))


class Moves(_Rows):
    def of(self, card_id: UUID) -> list[e.Move]:
        return self.all(m.Move.objects.filter(card_id=card_id).order_by("at", "id"))

    def by(self, person: UUID) -> list[e.Move]:
        return self.all(m.Move.objects.filter(by=person).order_by("id"))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.pipelines = Pipelines(m.Pipeline, e.Pipeline)
        self.stages = Stages(m.Stage, e.Stage, {"pipeline_id": "pipeline_id"})
        self.cards = Cards(m.Card, e.Card)
        self.moves = Moves(m.Move, e.Move)
