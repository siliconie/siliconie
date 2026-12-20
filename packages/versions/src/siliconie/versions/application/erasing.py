"""Taking things out for good: one content, files nobody names any more, and who a person was."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from ..domain import entities as e
from ..domain.errors import Refused
from .ports import as_uuid, files, now, store


def content(ctx: Context, repo: e.Repository, content_id: Any) -> e.Content:
    """Erase what an item said, in every revision that has it. The revisions stay."""
    s = store()
    found = s.contents.get(as_uuid(content_id, "no_such_content"), lock=True)
    if found is None or found.repository_id != repo.id:
        raise Refused("no_such_content")
    if found.erased_at is None:
        held = found.files
        found.title, found.body, found.fields, found.files, found.hash = "", "", {}, [], ""
        found.erased_at = now()
        s.contents.save(found)
        drop_files(ctx, held)
    return found


def drop_files(ctx: Context, ids: Iterable[str]) -> None:
    for file_id in ids:
        if not store().contents.using(file_id):
            files().remove(ctx, file_id)


def export(ctx: Context, person: UUID) -> list[dict[str, Any]]:
    return [{"repository": r.repository_id, "revision": r.id, "number": r.number, "message": r.message,
             "saved_at": r.created_at} for r in store().people.saved(person)]


def forget(ctx: Context, person: UUID) -> int:
    """What was saved is the place's work and stays; that this person did it goes."""
    return store().people.forget(person)
