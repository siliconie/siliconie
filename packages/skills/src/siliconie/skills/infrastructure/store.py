"""Skills' records in Django."""
from __future__ import annotations

from collections.abc import Collection
from dataclasses import fields
from typing import Any
from uuid import UUID

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


class _Rows:
    def __init__(self, model: Any, entity: Any, keys: dict[str, str] | None = None) -> None:
        self.model, self.entity = model, entity
        self.names = [f.name for f in fields(entity)]
        self.keys = keys or {}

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

    def many(self, ids: Collection[UUID]) -> list[Any]:
        return self.all(self.model.objects.filter(id__in=list(ids)).order_by("id"))

    def add(self, item: Any) -> None:
        self.model.objects.create(**self.values(item))

    def save(self, item: Any) -> None:
        values = self.values(item)
        values.pop("id")
        self.model.objects.filter(id=item.id).update(**values)

    def remove(self, key: UUID) -> None:
        self.model.objects.filter(id=key).delete()


class Skills(_Rows):
    def of(self, place: UUID, *, archived: bool = False, category: str = "", text: str = "") -> list[e.Skill]:
        rows = m.Skill.objects.filter(container_id=place, archived=archived)
        if category:
            rows = rows.filter(category=category.lower())
        if text:
            rows = rows.filter(name__icontains=text)
        return self.all(rows.order_by("category", "name"))

    def named(self, place: UUID, name: str) -> e.Skill | None:
        return self.out(m.Skill.objects.filter(container_id=place, name__iexact=name).first())


class Holdings(_Rows):
    def find(self, place: UUID, person_id: UUID, skill_id: UUID) -> e.Held | None:
        return self.out(m.Held.objects.filter(container_id=place, person_id=person_id, skill_id=skill_id).first())

    def of_person(self, place: UUID, person_id: UUID) -> list[e.Held]:
        return self.all(m.Held.objects.filter(container_id=place, person_id=person_id).order_by("-level", "id"))

    def of_people(self, place: UUID, people: Collection[UUID]) -> list[e.Held]:
        return self.all(m.Held.objects.filter(container_id=place, person_id__in=list(people)).order_by("id"))

    def everywhere(self, person_id: UUID) -> list[e.Held]:
        return self.all(m.Held.objects.filter(person_id=person_id).order_by("id"))

    def with_skill(self, skill_id: UUID, *, at_least: int = 1, verified: bool = False) -> list[e.Held]:
        rows = m.Held.objects.filter(skill_id=skill_id, level__gte=at_least)
        if verified:
            rows = rows.filter(verified_at__isnull=False)
        return self.all(rows.order_by("-level", "id")[:1000])

    def with_any(self, skill_ids: Collection[UUID]) -> list[e.Held]:
        return self.all(m.Held.objects.filter(skill_id__in=list(skill_ids)).order_by("id")[:5000])


class Needs(_Rows):
    def of(self, target_type: str, target_id: str) -> list[e.Need]:
        return self.all(m.Need.objects.filter(target_type=target_type, target_id=target_id).order_by("-required",
                                                                                                    "id"))

    def find(self, target_type: str, target_id: str, skill_id: UUID) -> e.Need | None:
        return self.out(m.Need.objects.filter(target_type=target_type, target_id=target_id, skill_id=skill_id).first())


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.skills = Skills(m.Skill, e.Skill)
        self.holdings = Holdings(m.Held, e.Held)
        self.needs = Needs(m.Need, e.Need)
