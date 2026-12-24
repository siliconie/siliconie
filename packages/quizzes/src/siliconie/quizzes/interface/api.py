"""What other packages (courses) use: a quiz's details, and how a person has done at it."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from ..application.ports import store
from ..domain import entities as e

__all__ = ["best", "quiz"]


def quiz(key: Any) -> dict[str, Any] | None:
    q = store().quizzes.get(UUID(str(key)))
    return {"id": q.id, "container": q.container_id, "title": q.title, "status": q.status,
            "pass_percent": q.pass_percent} if q else None


def best(key: Any, person: Any) -> dict[str, Any] | None:
    """A person's best marked attempt at a quiz, or none."""
    found = [a for a in store().attempts.of_person(UUID(str(key)), UUID(str(person))) if a.status == e.MARKED]
    if not found:
        return None
    a = max(found, key=lambda x: (x.percent or 0))
    return {"attempt": a.id, "percent": a.percent, "passed": a.passed}
