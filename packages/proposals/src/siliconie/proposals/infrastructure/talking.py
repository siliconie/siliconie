"""A proposal as a thread's subject: its author and the people who review it talk about it there. Drafts have no
thread. For repositories that their own package manages, only those who already took a part are in it."""
from __future__ import annotations

import dataclasses
from typing import Any
from uuid import UUID

from siliconie.kernel import allowed, plugin, registry

from siliconie.thread.interface.subjects import Subject
from siliconie.versions.interface import api as versions

from ..application.ports import as_uuid, store
from ..domain import entities as e
from ..domain.errors import Refused

READ, ACCEPT = "proposals.read", "proposals.accept"


def _proposal(subject_id: Any) -> e.Proposal | None:
    try:
        found = store().proposals.get(as_uuid(subject_id, "no_such_proposal"))
    except Refused:
        return None
    return found if found is not None and found.sent_at is not None else None


def _may(ctx: Any, p: e.Proposal, permission: str) -> bool:
    """May they, in the proposal's place?"""
    if ctx.actor.system:
        return True
    there = registry.one("kernel.container_directory").resolve(p.container_id)
    general = (versions.kind(p.kind) or {"managed": True})["managed"] is False
    return there is not None and general and allowed(dataclasses.replace(ctx, container=there), permission)


@plugin("proposals_thread", default=True)
class Proposals(Subject):
    type = e.PROPOSAL

    def place(self, ctx: Any, subject_id: str) -> UUID | None:
        found = _proposal(subject_id)
        return found.container_id if found else None

    def can_take_part(self, ctx: Any, subject_id: str) -> bool:
        p = _proposal(subject_id)
        if p is None:
            return False
        took = {p.author_id, *(r.person_id for r in store().reviews.of(p.id))} - {None}
        return ctx.actor.id in took or _may(ctx, p, READ)

    def can_moderate(self, ctx: Any, subject_id: str) -> bool:
        p = _proposal(subject_id)
        return p is not None and _may(ctx, p, ACCEPT)

    def people(self, ctx: Any, subject_id: str) -> list[UUID]:
        p = _proposal(subject_id)
        return [p.author_id] if p and p.author_id else []

    def title(self, ctx: Any, subject_id: str) -> str:
        p = _proposal(subject_id)
        return f"#{p.number} {p.title}" if p else ""

    def link(self, ctx: Any, subject_id: str) -> str:
        return f"/proposals/{subject_id}"


PLUGINS = [Proposals]
LISTENERS: list[Any] = []
