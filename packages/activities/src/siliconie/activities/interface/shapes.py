"""How activities are shown in answers."""
from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.identity.interface import api as identity
from siliconie.kernel import Context

from ..application.ports import subject_of
from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Rejected


def names(people: Iterable[UUID | None]) -> dict[UUID, str]:
    ids = list(dict.fromkeys(p for p in people if p is not None))
    return {k: a.display_name for k, a in identity.actors(ids).items()} if ids else {}


def _about(ctx: Context, a: e.Activity) -> str:
    if not a.subject_type:
        return ""
    try:
        return subject_of(a.subject_type).title(ctx, a.subject_id)
    except Rejected:
        return ""


def many(ctx: Context, found: list[e.Activity], at: datetime) -> list[dict[str, Any]]:
    who = names([x for a in found for x in (a.owner_id, a.done_by, *a.people)])
    return [{"id": a.id, "kind": a.kind, "title": a.title, "notes": a.notes, "subject_type": a.subject_type,
             "subject_id": a.subject_id, "subject_title": _about(ctx, a), "owner": a.owner_id,
             "owner_name": who.get(a.owner_id, ""),
             "people": [{"id": p, "name": who.get(p, "")} for p in a.people], "direction": a.direction,
             "due_at": a.due_at, "minutes": a.minutes, "remind_minutes": a.remind_minutes, "status": a.status,
             "overdue": rules.overdue(a, at), "outcome": a.outcome, "done_at": a.done_at, "done_by": a.done_by,
             "done_by_name": who.get(a.done_by, ""), "created_at": a.created_at, "updated_at": a.updated_at}
            for a in found]
