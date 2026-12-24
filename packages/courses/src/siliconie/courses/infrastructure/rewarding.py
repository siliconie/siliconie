"""Where achievements is installed: XP for each lesson done and for finishing a course."""
from __future__ import annotations

from typing import Any

from siliconie.achievements.interface import api as achievements
from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context


@on("courses.lesson.done")
def lesson_done(ctx: Context, event: Any) -> None:
    with system_context(event.container) as there:
        xp = int(there.settings("courses.lesson_xp"))
        if xp:
            achievements.award(there, event.person, xp, "lesson.done", f"lesson:{event.lesson}")


@on("courses.completed")
def completed(ctx: Context, event: Any) -> None:
    with system_context(event.container) as there:
        xp = int(there.settings("courses.course_xp"))
        achievements.award(there, event.person, xp, "course.completed", f"course:{event.course}")


PLUGINS: list[Any] = []
LISTENERS = [lesson_done, completed]
