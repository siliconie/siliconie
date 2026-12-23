"""Searching a place, for the people who run it: each sees what their roles allow. What members of a place find
(its shop, its listings) is surfacing's search, not this one."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from siliconie.kernel import Context, command, query

from ..application import indexing
from ..application.ports import refusals, sources, store
from . import shapes

MANAGE = ["manage"]
FIND, ADMIN = "search.find", "search.manage"
PERMISSIONS = [FIND, ADMIN]


@dataclass
class Search:
    q: str
    types: list[str] = field(default_factory=list)  # only these kinds, such as ["contacts.contact"]
    limit: int = 20


@query("search.find", permission=FIND, audiences=MANAGE)
def find(ctx: Context, data: Search) -> dict[str, Any]:
    """Everything here matching every word, that you may see, best first."""
    with refusals():
        got = indexing.search(ctx, data.q, data.types, limit=data.limit)
    return {"items": [shapes.hit(d, n) for d, n in got]}


@query("search.sources", permission=ADMIN, audiences=MANAGE)
def source_list(ctx: Context) -> dict[str, Any]:
    """The kinds of things that can be found, and how many of each are in the index here."""
    counts = store().documents.counts(ctx.container.id)
    return {"items": [{"type": s.type, "label": str(s.label), "count": counts.get(s.type, 0)} for s in sources()],
            "counts": counts}


@dataclass
class Reindex:
    type: str = ""  # one kind; all if empty


@command("search.reindex", permission=ADMIN, audiences=MANAGE)
def reindex(ctx: Context, data: Reindex) -> dict[str, Any]:
    """Rebuild the index here from what each kind lists now."""
    with refusals():
        return {"indexed": indexing.reindex(ctx, data.type)}


OPERATIONS = [find, source_list, reindex]
