"""How cases are shown in answers."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from siliconie.identity.interface import api as identity
from siliconie.kernel import Context

from ..application.ports import subject_of
from ..domain import entities as e
from ..domain.errors import Rejected


def names(people: Iterable[UUID | None]) -> dict[UUID, str]:
    ids = list(dict.fromkeys(p for p in people if p is not None))
    return {k: a.display_name for k, a in identity.actors(ids).items()} if ids else {}


def _about(ctx: Context, c: e.Case) -> str:
    if not c.subject_type:
        return ""
    try:
        return subject_of(c.subject_type).title(ctx, c.subject_id)
    except Rejected:
        return ""


def many(ctx: Context, found: list[e.Case]) -> list[dict[str, Any]]:
    who = names([x for c in found for x in (c.raised_by, c.assignee_id)])
    return [{"id": c.id, "number": c.number, "title": c.title, "description": c.description, "category": c.category,
             "priority": c.priority, "status": c.status, "confidential": c.confidential,
             "subject_type": c.subject_type, "subject_id": c.subject_id, "subject_title": _about(ctx, c),
             "raised_by": c.raised_by, "raised_by_name": who.get(c.raised_by, ""), "assignee": c.assignee_id,
             "assignee_name": who.get(c.assignee_id, ""), "respond_by": c.respond_by, "resolve_by": c.resolve_by,
             "responded_at": c.responded_at, "resolved_at": c.resolved_at, "closed_at": c.closed_at,
             "respond_missed": c.respond_missed_at is not None, "resolve_missed": c.resolve_missed_at is not None,
             "level": c.level, "resolution": c.resolution, "created_at": c.created_at, "updated_at": c.updated_at,
             "contact": c.contact, "channel": c.channel}
            for c in found]


def raised(c: e.Case) -> dict[str, Any]:
    """What the person who raised it sees: not who handles it, its targets or level."""
    return {"id": c.id, "number": c.number, "title": c.title, "description": c.description, "category": c.category,
            "priority": c.priority, "status": c.status, "confidential": c.confidential, "resolution": c.resolution,
            "created_at": c.created_at, "resolved_at": c.resolved_at, "container": c.container_id}


def notes(found: list[e.Note]) -> list[dict[str, Any]]:
    who = names(n.author_id for n in found)
    return [{"id": n.id, "kind": n.kind, "text": n.text, "author": n.author_id, "author_name": who.get(n.author_id, ""),
             "at": n.created_at} for n in found]
