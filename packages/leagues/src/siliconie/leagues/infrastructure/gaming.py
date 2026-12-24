"""Where games is installed: game leagues, counting each entrant's best score during the league."""
from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.games.interface import api as games
from siliconie.kernel import plugin

from ..application.ports import Games


@plugin("games", default=True)
class GamesLink(Games):
    def game(self, key: UUID) -> dict[str, Any] | None:
        return games.game(key)

    def best(self, key: UUID, person: UUID, since: datetime | None, until: datetime | None
             ) -> dict[str, Any] | None:
        return games.best(key, person, since=since, until=until)


PLUGINS: list[Any] = [GamesLink]
LISTENERS: list[Any] = []
