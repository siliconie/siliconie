"""Recipes' records in Django."""
from __future__ import annotations

from dataclasses import fields
from typing import Any
from uuid import UUID

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


def _out(row: Any) -> e.Recipe | None:
    return e.Recipe(**{f.name: getattr(row, f.name) for f in fields(e.Recipe)}) if row is not None else None


def _values(item: e.Recipe) -> dict[str, Any]:
    return {f.name: getattr(item, f.name) for f in fields(item)}


class Recipes:
    def get(self, key: UUID) -> e.Recipe | None:
        return _out(m.Recipe.objects.filter(id=key).first())

    def add(self, item: e.Recipe) -> None:
        m.Recipe.objects.create(**_values(item))

    def save(self, item: e.Recipe) -> None:
        values = _values(item)
        values.pop("id")
        m.Recipe.objects.filter(id=item.id).update(**values)

    def of(self, place: UUID) -> list[e.Recipe]:
        rows = m.Recipe.objects.filter(container_id=place).order_by("category", "sort_order", "name", "id")
        return [_out(x) for x in rows[:2000]]


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.recipes = Recipes()
