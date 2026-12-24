"""What other packages (such as leagues) may ask of games."""
from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from ..application.ports import store
from ..domain import rules


def game(key: Any) -> dict[str, Any] | None:
    g = store().games.get(UUID(str(key)))
    return {"id": g.id, "container": g.container_id, "title": g.title, "status": g.status} if g else None


def best(key: Any, person: UUID, *, since: datetime | None = None, until: datetime | None = None
         ) -> dict[str, Any] | None:
    """A person's best finished run of a game, among those started between ``since`` and ``until``."""
    runs = [r for r in store().runs.of_game(UUID(str(key)), done=True) if r.person_id == person
            and (since is None or r.started_at >= since) and (until is None or r.started_at <= until)]
    found = rules.ranked(runs)
    if not found:
        return None
    r = found[0]
    return {"run": r.id, "score": r.score, "correct": r.correct, "seconds": r.seconds_taken}
