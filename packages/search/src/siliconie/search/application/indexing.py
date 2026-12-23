"""Putting things in the index, rebuilding it, and searching it."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id
from siliconie.kernel.client import allowed

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .ports import Found, now, source_of, sources, store


def put(place: UUID, type_: str, source_id: Any, given: dict[str, Any]) -> e.Document:
    if not type_ or len(type_) > 80:
        raise Rejected("type", "required")
    clean = rules.tidy(given)
    if not clean["permission"]:
        plug = source_of(type_)
        clean["permission"] = plug.permission if plug else ""
    if not clean["permission"] and not clean["public"]:
        raise Rejected("permission", "search_permission_needed")
    d = e.Document(id=new_id(), container_id=place, type=type_, source_id=str(source_id)[:80], indexed_at=now(),
                   **clean)
    store().documents.put(d)
    return d


def remove(type_: str, source_id: Any) -> int:
    return store().documents.remove(type_, str(source_id))


def _doc(place: UUID, type_: str, permission: str, f: Found) -> e.Document:
    clean = rules.tidy({"title": f.title, "snippet": f.snippet, "body": f.body, "link": f.link, "facts": f.facts,
                        "public": f.public, "permission": f.permission or permission})
    return e.Document(id=new_id(), container_id=place, type=type_, source_id=str(f.source_id)[:80],
                      indexed_at=now(), **clean)


def reindex(ctx: Context, type_: str = "") -> dict[str, int]:
    place = ctx.container.id
    chosen = [source_of(type_)] if type_ else sources()
    if type_ and chosen[0] is None:
        raise Refused("no_such_search_source")
    out = {}
    for plug in chosen:
        docs = [_doc(place, plug.type, plug.permission, f) for f in plug.everything(place)]
        out[plug.type] = store().documents.replace(place, plug.type, docs)
    ctx.changed("search.index", resource=place)
    return out


def search(ctx: Context, q: Any, types_: list[str], *, limit: int) -> list[tuple[e.Document, int]]:
    """Matching every word, leaving out what the person may not see. A thing marked ``public`` needs no permission."""
    terms = rules.words(q)
    limit = max(1, min(limit, e.MOST_RESULTS))
    found = store().documents.matching(ctx.container.id, terms, types_, limit * 4)
    may: dict[str, bool] = {}
    out = []
    for d in found:
        if not d.public:
            if d.permission not in may:
                may[d.permission] = bool(d.permission) and allowed(ctx, d.permission)
            if not may[d.permission]:
                continue
        out.append((d, rules.rank(d, terms)))
    out.sort(key=lambda x: (-x[1], -(x[0].indexed_at.timestamp() if x[0].indexed_at else 0)))
    return out[:limit]
