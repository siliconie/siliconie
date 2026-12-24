"""Telling questions which questions and pools quizzes use, so they are archived rather than removed."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import plugin
from siliconie.questions.interface.api import Uses

from ..application.ports import store


@plugin("quizzes", default=True)
class Holds(Uses):
    def question_used(self, question: UUID) -> bool:
        return store().quizzes.using_question(str(question)) or store().attempts.asked(str(question))

    def pool_used(self, pool: UUID) -> bool:
        return store().quizzes.using_pool(pool)
