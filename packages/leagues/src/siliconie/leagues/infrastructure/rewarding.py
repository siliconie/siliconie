"""Where achievements is installed: a prize's XP when a league is settled."""
from __future__ import annotations

from typing import Any

from siliconie.achievements.interface import api as achievements
from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context


@on("leagues.placed")
def placed(ctx: Context, event: Any) -> None:
    if event.xp:
        with system_context(event.container) as there:
            achievements.award(there, event.person, event.xp, "league.prize", f"league:{event.league}")


PLUGINS: list[Any] = []
LISTENERS = [placed]
