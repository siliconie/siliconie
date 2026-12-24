"""What other packages (quizzes, games, courses) use: a question as asked, marking an answer, and drawing from a
pool. Plug in a ``questions.uses`` source to keep questions you use from being removed."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from ..application import bank
from ..application.ports import Uses, store
from ..domain import entities as e
from ..domain import rules

__all__ = ["Uses", "check", "draw", "explanation", "question", "shown", "pool"]


def _get(key: Any) -> e.Question | None:
    return store().questions.get(UUID(str(key)))


def question(key: Any) -> dict[str, Any] | None:
    """A question with its key, for the package asking it; never pass this on to the person answering."""
    q = _get(key)
    return {"id": q.id, "container": q.container_id, "kind": q.kind, "points": q.points,
            "difficulty": q.difficulty, "tags": q.tags, "status": q.status} if q else None


def shown(key: Any, *, seed: Any = None) -> dict[str, Any] | None:
    """The question as the person answering sees it."""
    q = _get(key)
    return rules.shown(q, seed=seed) if q else None


def explanation(key: Any) -> dict[str, Any] | None:
    """The explanation and right answer, for after it is answered, where the asker allows."""
    q = _get(key)
    return {"explanation": q.explanation, "key": q.key} if q else None


def check(key: Any, response: Any, worth: Decimal | None = None) -> dict[str, Any]:
    """Mark an answer: {answered, correct, points, needs_marking}."""
    q = _get(key)
    if q is None:
        return {"answered": False, "correct": False, "points": Decimal(0), "needs_marking": False}
    return rules.check(q, response, worth)


def pool(key: Any) -> dict[str, Any] | None:
    p = store().pools.get(UUID(str(key)))
    return {"id": p.id, "container": p.container_id, "name": p.name, "size": len(bank.in_pool(p))} if p else None


def draw(key: Any, count: int, *, seed: Any = None, spread: bool = True) -> list[UUID]:
    """Ids of up to ``count`` active questions from a pool, at random."""
    p = store().pools.get(UUID(str(key)))
    if p is None:
        return []
    return [q.id for q in rules.draw(bank.in_pool(p), count, seed=seed, spread=spread)]
