"""How games are shown in answers."""
from __future__ import annotations

from typing import Any

from siliconie.identity.interface import api as identity

from ..application import playing
from ..domain import entities as e


def game(g: e.Game, *, staff: bool = False) -> dict[str, Any]:
    out = {"id": g.id, "title": g.title, "summary": g.summary, "picture": g.picture, "count": g.count,
           "seconds": g.seconds, "lives": g.lives, "points": g.points, "speed_bonus": g.speed_bonus,
           "plays": g.plays, "status": g.status}
    if staff:
        out.update({"items": g.items, "pool": g.pool_id, "opened_at": g.opened_at})
    return out


def run(r: e.Run, *, last: dict[str, Any] | None = None) -> dict[str, Any]:
    out = {"id": r.id, "game": r.game_id, "status": r.status, "score": r.score, "correct": r.correct,
           "answered": len(r.answers), "total": len(r.questions), "lives_left": r.lives_left,
           "started_at": r.started_at, "finished_at": r.finished_at, "seconds_taken": r.seconds_taken,
           "current": playing.current(r)}
    if last is not None:
        out["last"] = last
    return out


def board(runs: list[e.Run]) -> list[dict[str, Any]]:
    names = identity.actors([r.person_id for r in runs])
    return [{"place": i + 1, "person": r.person_id,
             "name": names[r.person_id].display_name if r.person_id in names else "", "score": r.score,
             "correct": r.correct, "seconds": r.seconds_taken} for i, r in enumerate(runs)]
