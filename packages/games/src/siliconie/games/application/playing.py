"""Playing: start a run (or carry on the one in play), answer the current question against the clock, and the best
scores."""
from __future__ import annotations

import random
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, new_id
from siliconie.questions.interface import api as questions

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused
from .events import Finished
from .ports import as_uuid, now, store


def _open(ctx: Context, key: UUID) -> e.Game:
    g = store().games.get(key)
    if g is None or g.container_id != ctx.container.id or g.status != e.OPEN:
        raise Refused("no_such_game")
    if not containers.is_member(ctx.actor.id, g.container_id, through_ancestors=True):
        raise Refused("no_such_game")
    return g


def catalog(ctx: Context) -> list[e.Game]:
    if not containers.is_member(ctx.actor.id, ctx.container.id, through_ancestors=True):
        return []
    return store().games.of(ctx.container.id, status=e.OPEN)


def _draw(g: e.Game, seed: str) -> list[str]:
    if g.pool_id is not None:
        return [str(x) for x in questions.draw(g.pool_id, g.count, seed=seed)]
    found = [x for x in g.items if (q := questions.question(x)) and q["status"] == "active"]
    random.Random(seed).shuffle(found)
    return found[:g.count]


def play(ctx: Context, key: UUID) -> e.Run:
    g = _open(ctx, key)
    going = store().runs.playing(g.id, ctx.actor.id)
    if going is not None:
        return going
    if g.plays and store().runs.played(g.id, ctx.actor.id) >= g.plays:
        raise Refused("no_plays_left")
    run_id = new_id()
    asked = _draw(g, str(run_id))
    if not asked:
        raise Refused("game_has_no_questions")
    at = now()
    r = e.Run(id=run_id, game_id=g.id, container_id=g.container_id, person_id=ctx.actor.id, questions=asked,
              lives_left=g.lives or None, started_at=at, asked_at=at)
    store().runs.add(r)
    return r


def mine(ctx: Context, key: UUID, *, lock: bool = False) -> e.Run:
    r = store().runs.locked(key) if lock else store().runs.get(key)
    if r is None or r.person_id != ctx.actor.id or r.container_id != ctx.container.id:
        raise Refused("no_such_game_run")
    return r


def current(r: e.Run) -> dict[str, Any] | None:
    """The question in play, as the player sees it, and the seconds left for it."""
    if r.status != e.PLAYING:
        return None
    g = store().games.get(r.game_id)
    q = questions.shown(r.questions[r.index], seed=str(r.id))
    left = None
    if g.seconds:
        left = max(0, g.seconds - int((now() - r.asked_at).total_seconds()))
    return {"number": r.index + 1, "of": len(r.questions), "seconds_left": left, "question": q}


def _finish(ctx: Context, r: e.Run, status: str) -> None:
    r.status = status
    r.finished_at = now()
    r.seconds_taken = int((r.finished_at - r.started_at).total_seconds())
    ctx.emit(Finished(run=r.id, game=r.game_id, container=r.container_id, person=r.person_id, score=r.score,
                      correct=r.correct, total=len(r.questions), status=status))


def answer(ctx: Context, key: UUID, question: Any, response: Any) -> tuple[e.Run, dict[str, Any]]:
    """Answer the question in play. A late answer counts as wrong; a wrong one costs a life."""
    r = mine(ctx, key, lock=True)
    if r.status != e.PLAYING:
        raise Refused("run_over")
    asked = str(as_uuid(question, "question"))
    if asked != r.questions[r.index]:
        raise Refused("not_the_current_question")
    g = store().games.get(r.game_id)
    at = now()
    used = (at - r.asked_at).total_seconds()
    late = bool(g.seconds) and used > g.seconds + e.GRACE_SECONDS
    marked = {"correct": False, "points": Decimal(0)} if late else questions.check(asked, response, Decimal(1))
    share = Decimal(str(marked["points"]))
    got = 0 if late else rules.score(g.points, share, seconds=g.seconds, used=used, bonus=g.speed_bonus)
    right = bool(marked["correct"]) and not late
    r.score += got
    r.correct += 1 if right else 0
    if share <= 0 and r.lives_left is not None:
        r.lives_left -= 1
    r.answers.append({"question": asked, "correct": right, "late": late, "points": got,
                      "seconds": round(used, 1)})
    r.index += 1
    r.asked_at = at
    if r.lives_left is not None and r.lives_left <= 0:
        _finish(ctx, r, e.OUT)
    elif r.index >= len(r.questions):
        _finish(ctx, r, e.FINISHED)
    store().runs.save(r)
    told = questions.explanation(asked) or {}
    return r, {"correct": right, "late": late, "points": got, "explanation": told.get("explanation", "")}


def board(g: e.Game, limit: int = 50) -> list[e.Run]:
    return rules.ranked(store().runs.of_game(g.id, done=True))[:limit]
