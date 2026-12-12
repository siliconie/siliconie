"""Form answers as a thread's subject, where form is installed: the person who answered a form and the people
who read the form's answers talk about the answer in its thread. The thread lives in the form's place. Anonymous
answers have no thread: there is nobody to talk to."""
from __future__ import annotations

import dataclasses
from typing import Any
from uuid import UUID

from siliconie.kernel import ResourceRef, allowed, plugin, registry

from siliconie.form.interface import api as form

from ..application.ports import Subject, as_uuid

TYPE = "form.response"


def _answer(subject_id: Any) -> dict[str, Any] | None:
    try:
        found = form.answer(as_uuid(subject_id))
    except ValueError:
        return None
    return found if found is not None and found["respondent"] is not None else None


def _reader(ctx: Any, found: dict[str, Any]) -> bool:
    """May they read the form's answers, in the form's place?"""
    if ctx.actor.system:
        return True
    there = registry.one("kernel.container_directory").resolve(found["container"])
    if there is None:
        return False
    return allowed(dataclasses.replace(ctx, container=there), form.ANSWERS_READ,
                   ResourceRef(form.RESOURCE, str(found["form"])))


@plugin("form_response", default=True)
class FormAnswers(Subject):
    type = TYPE

    def place(self, ctx: Any, subject_id: str) -> UUID | None:
        found = _answer(subject_id)
        return None if found is None else found["container"]

    def can_take_part(self, ctx: Any, subject_id: str) -> bool:
        found = _answer(subject_id)
        return found is not None and (found["respondent"] == ctx.actor.id or _reader(ctx, found))

    def can_moderate(self, ctx: Any, subject_id: str) -> bool:
        found = _answer(subject_id)
        return found is not None and _reader(ctx, found)

    def people(self, ctx: Any, subject_id: str) -> list[UUID]:
        found = _answer(subject_id)
        return [] if found is None else [found["respondent"]]

    def title(self, ctx: Any, subject_id: str) -> str:
        found = _answer(subject_id)
        return "" if found is None else found["form_title"]

    def link(self, ctx: Any, subject_id: str) -> str:
        found = _answer(subject_id)
        return "" if found is None else f"/answers/{found['id']}"  # the apps' page for an answer's thread


PLUGINS = [FormAnswers]
LISTENERS: list[Any] = []
