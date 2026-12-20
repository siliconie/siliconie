"""How versions' records are shown."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from ..application.ports import Kind, store
from ..application.reading import At
from ..domain import entities as e
from ..domain.content import Field


def _field(f: Field) -> dict[str, Any]:
    return {"key": f.key, "kind": f.kind, "label": str(f.label or f.key), "required": f.required, "many": f.many,
            "options": list(f.options), "most": f.most}


def kind(name: str, k: Kind) -> dict[str, Any]:
    return {"kind": name, "label": str(k.label or name), "managed": k.managed, "items": [
        {"type": t.key, "label": str(t.label or t.key), "body": t.body,
         "under": None if t.under is None else list(t.under), "fields": [_field(f) for f in t.fields]}
        for t in k.items]}


def repository(r: e.Repository) -> dict[str, Any]:
    return {"id": r.id, "kind": r.kind, "title": r.title, "description": r.description, "status": r.status,
            "subject_type": r.subject_type, "subject_id": r.subject_id, "main": r.main_id, "revisions": r.revisions,
            "created_by": r.created_by, "created_at": r.created_at, "updated_at": r.updated_at}


def branch(b: e.Branch) -> dict[str, Any]:
    return {"id": b.id, "name": b.name, "head": b.head_id, "base": b.base_id, "status": b.status,
            "protected": b.protected, "created_by": b.created_by, "created_at": b.created_at,
            "updated_at": b.updated_at}


def revision(r: e.Revision | None) -> dict[str, Any] | None:
    if r is None:
        return None
    counts = {how: 0 for how in (e.ADDED, e.EDITED, e.MOVED, e.REMOVED)}
    for x in r.changed.values():
        for how in x["how"]:
            counts[how] += 1
    return {"id": r.id, "number": r.number, "branch": r.branch_id, "parent": r.parent_id, "merged": r.merged_id,
            "how": r.how, "message": r.message, "items": r.items, "counts": counts, "created_by": r.created_by,
            "created_at": r.created_at}


def edition(x: e.Edition) -> dict[str, Any]:
    return {"id": x.id, "name": x.name, "note": x.note, "revision": x.revision_id, "created_by": x.created_by,
            "created_at": x.created_at}


def content(x: e.Content | None) -> dict[str, Any] | None:
    if x is None:
        return None
    return {"id": x.id, "title": x.title, "body": x.body, "fields": x.fields, "erased": x.erased_at is not None}


def _types(repository_id: UUID, ids: list[UUID]) -> dict[UUID, str]:
    return store().items.types(repository_id, ids)


def tree(shown: At) -> dict[str, Any]:
    """Every item in reading order, without bodies and fields."""
    entries = shown.tree.entries
    types = _types(shown.repository.id, list(entries))
    titles = store().contents.titles([x.content for x in entries.values()])
    return {"repository": shown.repository.id, "revision": revision(shown.revision), "items": [
        {"id": i, "type": types.get(i, ""), "parent": entries[i].parent, "depth": depth, "content": entries[i].content,
         "title": titles.get(entries[i].content, "")} for i, depth in shown.tree.walk()]}


def items(shown: At, found: list[tuple[UUID, e.Content]]) -> list[dict[str, Any]]:
    types = _types(shown.repository.id, [i for i, _ in found])
    return [{"id": i, "type": types.get(i, ""), "parent": shown.tree.entries[i].parent, "content": content(x)}
            for i, x in found]


def compared(a: At, b: At, changed: dict[UUID, list[str]]) -> dict[str, Any]:
    types = _types(a.repository.id, list(changed))
    was, now = ({i: x.tree.entries[i] for i in changed if i in x.tree} for x in (a, b))
    titles = store().contents.titles([x.content for x in [*was.values(), *now.values()]])
    out = []
    for i, how in changed.items():
        before, after = was.get(i), now.get(i)
        out.append({"id": i, "type": types.get(i, ""), "how": how,
                    "title": titles.get((after or before).content, ""),
                    "title_before": titles.get(before.content, "") if before else None,
                    "parent": after.parent if after else None, "parent_before": before.parent if before else None})
    return {"old": revision(a.revision), "new": revision(b.revision), "items": out}


def item_compared(found: dict[str, Any]) -> dict[str, Any]:
    return {**found, "old": content(found["old"]), "new": content(found["new"])}
