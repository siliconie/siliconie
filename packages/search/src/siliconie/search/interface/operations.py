"""Searching a place: its people who run it see what their roles allow (``manage``); members see what is public
there (``member``)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from siliconie.kernel import Context, command, query

from ..application import indexing
from ..application.ports import refusals, sources, store
from . import shapes

MANAGE, MEMBER = ["manage"], ["member"]
FIND, ADMIN, PUBLIC = "search.find", "search.manage", "search.public"
PERMISSIONS = [FIND, ADMIN, PUBLIC]


@dataclass
class Search:
    q: str
    types: list[str] = field(default_factory=list)  # only these kinds, such as ["contacts.contact"]
    limit: int = 20


@query("search.find", permission=FIND, audiences=MANAGE)
def find(ctx: Context, data: Search) -> dict[str, Any]:
    """Everything here matching every word, that you may see, best first."""
    with refusals():
        got = indexing.search(ctx, data.q, data.types, public_only=False, limit=data.limit)
    return {"items": [shapes.hit(d, n) for d, n in got]}


@query("search.public", permission=PUBLIC, audiences=MEMBER)
def public(ctx: Context, data: Search) -> dict[str, Any]:
    """What is public here, matching every word."""
    with refusals():
        got = indexing.search(ctx, data.q, data.types, public_only=True, limit=data.limit)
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


OPERATIONS = [find, public, source_list, reindex]
