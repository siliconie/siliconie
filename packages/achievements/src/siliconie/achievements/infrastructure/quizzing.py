"""Where quizzes is installed: XP for each finished quiz, by its score, and a count of quizzes passed."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context

from ..application import earning


@on("quizzes.finished")
def finished(ctx: Context, event: Any) -> None:
    with system_context(event.container) as there:
        most = int(there.settings("achievements.quiz_xp"))
        if event.percent is None or most <= 0:
            return
        xp = round(float(event.percent) / 100 * most)
        earning.award(there, event.person, xp, "quiz.finished", f"quiz:{event.attempt}")
        if event.passed:
            earning.award(there, event.person, 0, "quiz.passed", f"quiz-passed:{event.quiz}")


PLUGINS: list[Any] = []
LISTENERS = [finished]
