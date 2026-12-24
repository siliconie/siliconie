"""Where quizzes is installed: passing a quiz finishes the course lessons that use it."""
from __future__ import annotations

from typing import Any

from uuid import UUID

from siliconie.kernel import Context, on, plugin
from siliconie.quizzes.interface import api as quizzes

from ..application import learning
from ..application.ports import Quizzes


@plugin("quizzes", default=True)
class QuizLink(Quizzes):
    def quiz(self, key: UUID) -> dict[str, Any] | None:
        return quizzes.quiz(key)

    def best(self, key: UUID, person: UUID) -> dict[str, Any] | None:
        return quizzes.best(key, person)


@on("quizzes.finished")
def finished(ctx: Context, event: Any) -> None:
    learning.quiz_finished(event.quiz, event.person)


PLUGINS: list[Any] = [QuizLink]
LISTENERS = [finished]
