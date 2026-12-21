"""Links for everyone signed in (``member``). What a person may do comes from the things a link joins: they must see
both, and may change the thing it goes from to make a link that stands; otherwise it is a suggestion."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from siliconie.kernel import Context, Limit, Page, command, page_of, query

from ..application import linking
from ..application.ports import kinds, refusals
from . import shapes

MEMBER = ["member"]
USE = "links.use"
PERMISSIONS = [USE]
MAKING = (Limit(60, 60, per="actor"), Limit(600, 3600, per="actor"))


def _told(ctx: Context, found: list[Any]) -> dict[tuple[str, str], dict[str, Any]]:
    return linking.about(ctx, [k for x in found for k in (x.source.key, x.target.key)])


@query("links.kind.list", permission=USE, audiences=MEMBER)
def kind_list(ctx: Context) -> dict[str, Any]:
    """The kinds of link there are: how each reads both ways, and what it may join."""
    return {"items": [shapes.kind(k) for k in sorted(kinds().values(), key=lambda k: k.kind)]}


@dataclass
class Of(Page):
    type: str = ""
    id: str = ""
    kinds: list[str] = field(default_factory=list)  # empty: every kind
    status: str = ""  # empty: those that stand and suggestions


@query("links.list", permission=USE, audiences=MEMBER)
def listing(ctx: Context, data: Of) -> dict[str, Any]:
    """A thing's links both ways, oldest first. Links to things you may not see are left out."""
    with refusals():
        def fetch(after: str | None, limit: int) -> list[Any]:
            return linking.listed(ctx, data.type, data.id, kinds=data.kinds, status=data.status, after=after,
                                  limit=limit)

        out = page_of(ctx, fetch, data)
        told = _told(ctx, out["items"])
        return {**out, "items": [shapes.link(x, told) for x in out["items"]]}


@dataclass
class Around:
    type: str
    id: str
    depth: int = 1  # steps out, 1 to 3
    kinds: list[str] = field(default_factory=list)
    suggested: bool = False  # also links that wait for a decision


@query("links.map", permission=USE, audiences=MEMBER)
def map_(ctx: Context, data: Around) -> dict[str, Any]:
    """The things around one and the links between them, up to 500 things. ``step`` says how far out each is."""
    with refusals():
        found = linking.mapped(ctx, data.type, data.id, depth=data.depth, kinds=data.kinds, suggested=data.suggested)
    return {"nodes": found["nodes"], "links": [shapes.link(x) for x in found["links"]], "cut": found["cut"]}


@dataclass
class Make:
    kind: str
    from_type: str
    from_id: str
    to_type: str
    to_id: str
    note: str = ""


@command("links.create", permission=USE, audiences=MEMBER, limits=MAKING)
def create(ctx: Context, data: Make) -> dict[str, Any]:
    """Link two things you may see. It stands when you may change the first one; otherwise it is suggested, and
    waits for someone who may."""
    with refusals():
        made = linking.create(ctx, data.kind, data.from_type, data.from_id, data.to_type, data.to_id, data.note)
        return shapes.link(made, _told(ctx, [made]))


@dataclass
class Decide:
    id: str
    accept: bool


@command("links.decide", permission=USE, audiences=MEMBER, limits=MAKING)
def decide(ctx: Context, data: Decide) -> dict[str, Any]:
    """Confirm or reject a suggested link, when you may change the thing it goes from."""
    with refusals():
        decided = linking.decide(ctx, data.id, data.accept)
        return shapes.link(decided, _told(ctx, [decided]))


@dataclass
class One:
    id: str


@command("links.remove", permission=USE, audiences=MEMBER, limits=MAKING)
def remove(ctx: Context, data: One) -> dict[str, Any]:
    """Remove a link, when you may change the thing it goes from; your own suggestion, also otherwise."""
    with refusals():
        linking.remove(ctx, data.id)
    return {"removed": True}


OPERATIONS = [kind_list, listing, map_, create, decide, remove]
