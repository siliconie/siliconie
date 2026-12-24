"""Where achievements is installed: XP for each right answer in a game."""
from __future__ import annotations

from typing import Any

from siliconie.achievements.interface import api as achievements
from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context


@on("games.finished")
def finished(ctx: Context, event: Any) -> None:
    with system_context(event.container) as there:
        xp = int(there.settings("games.xp_per_correct")) * event.correct
        achievements.award(there, event.person, xp, "game.played", f"game-run:{event.run}")


PLUGINS: list[Any] = []
LISTENERS = [finished]
