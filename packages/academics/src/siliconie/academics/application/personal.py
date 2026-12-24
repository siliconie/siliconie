"""A person's data in academics: the classes they lead and the subjects they teach, everywhere."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    s = store()
    return {"class_teacher_of": [{"place": str(c.container_id), "class": c.name} for c in s.classes.led_by(person)],
            "teaches": [{"class": str(t.class_id), "subject": str(t.subject_id)} for t in s.teachings.by_teacher(
                person)]}


def erase(ctx: Context, person: UUID) -> int:
    """They stop being named as a teacher; the classes and subjects stay with the place."""
    s, n = store(), 0
    for c in s.classes.led_by(person):
        c.teacher_id = None
        s.classes.save(c)
        n += 1
    for t in s.teachings.by_teacher(person):
        t.teacher_id = None
        s.teachings.save(t)
        n += 1
    return n
