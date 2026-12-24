"""Games' records in Django."""
from __future__ import annotations

from dataclasses import fields
from typing import Any
from uuid import UUID

from siliconie.kernel import plugin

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

    def add(self, item: Any) -> None:
        self.model.objects.create(**self.values(item))

    def save(self, item: Any) -> None:
        values = self.values(item)
        values.pop("id")
        self.model.objects.filter(id=item.id).update(**values)

    def remove(self, key: UUID) -> None:
        self.model.objects.filter(id=key).delete()


class Games(_Rows):
    def of(self, place: UUID, *, status: str = "") -> list[e.Game]:
        rows = m.Game.objects.filter(container_id=place)
        if status:
            rows = rows.filter(status=status)
        return self.all(rows.order_by("title", "id"))


class Runs(_Rows):
    def locked(self, key: UUID) -> e.Run | None:
        return self.out(m.Run.objects.select_for_update().filter(id=key).first())

    def of_game(self, game: UUID, *, done: bool = False) -> list[e.Run]:
        rows = m.Run.objects.filter(game_id=game)
        if done:
            rows = rows.exclude(status=e.PLAYING)
        return self.all(rows.order_by("-started_at", "id"))

    def playing(self, game: UUID, person: UUID) -> e.Run | None:
        return self.out(m.Run.objects.filter(game_id=game, person_id=person, status=e.PLAYING).first())

    def played(self, game: UUID, person: UUID) -> int:
        return m.Run.objects.filter(game_id=game, person_id=person).exclude(status=e.PLAYING).count()

    def of_person(self, place: UUID, person: UUID) -> list[e.Run]:
        return self.all(m.Run.objects.filter(container_id=place, person_id=person).order_by("-started_at")[:100])

    def any_of(self, game: UUID) -> bool:
        return m.Run.objects.filter(game_id=game).exists()


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.games = Games(m.Game, e.Game)
        self.runs = Runs(m.Run, e.Run)
