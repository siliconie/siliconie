"""A case as a thread's subject, where thread is installed: the person who raised it and the staff who handle it
talk there. Confidential cases are talked about only by those who may see them."""
from __future__ import annotations

import dataclasses
from typing import Any
from uuid import UUID

from siliconie.kernel import allowed, plugin, registry
from siliconie.thread.interface.subjects import Subject

from ..application.cases import CONFIDENTIAL
from ..application.ports import store
from ..domain import entities as e

READ, WRITE = "cases.read", "cases.manage"


def _case(subject_id: Any) -> e.Case | None:
    try:
        return store().cases.get(UUID(str(subject_id)))
    except ValueError:
        return None


def _may(ctx: Any, c: e.Case, permission: str) -> bool:
    if ctx.actor.system:
        return True
    there = registry.one("kernel.container_directory").resolve(c.container_id)
    if there is None:
        return False
    here = dataclasses.replace(ctx, container=there)
    if c.confidential and ctx.actor.id != c.assignee_id and not allowed(here, CONFIDENTIAL):
        return False
    return allowed(here, permission)


@plugin("cases_thread", default=True)
class Cases(Subject):
    type = e.CASE

    def place(self, ctx: Any, subject_id: str) -> UUID | None:
        found = _case(subject_id)
        return found.container_id if found else None

    def can_take_part(self, ctx: Any, subject_id: str) -> bool:
        c = _case(subject_id)
        return c is not None and (ctx.actor.id in (c.raised_by, c.assignee_id) or _may(ctx, c, READ))

    def can_moderate(self, ctx: Any, subject_id: str) -> bool:
        c = _case(subject_id)
        return c is not None and _may(ctx, c, WRITE)

    def people(self, ctx: Any, subject_id: str) -> list[UUID]:
        c = _case(subject_id)
        return [p for p in (c.raised_by, c.assignee_id) if p] if c else []

    def title(self, ctx: Any, subject_id: str) -> str:
        c = _case(subject_id)
        return f"#{c.number} {c.title}" if c else ""

    def link(self, ctx: Any, subject_id: str) -> str:
        return f"/cases/{subject_id}"


PLUGINS = [Cases]
LISTENERS: list[Any] = []
