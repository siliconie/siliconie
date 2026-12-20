"""Merging one branch into another: working out what would happen, and doing it."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from siliconie.versions.interface import api as versions

from ..domain import trees
from ..domain.entities import Picked
from ..domain.errors import Refused, Rejected
from ..domain.graph import Graph
from ..domain.trees import Merged, Node, Says, Tree
from .events import BranchMerged
from .ports import now, store

DEEP = 3  # merges of bases under merges of bases, past which the first base does
MAX_SETTLED = 2000


@dataclass
class Plan:
    """What merging the source would do to the target."""

    repository: dict[str, Any]
    target: dict[str, Any]  # the branches
    source: dict[str, Any]
    bases: list[UUID]
    merged: Merged
    says: Says
    taken: set[UUID] = field(default_factory=set)  # the source's changes that are taken
    also: set[UUID] = field(default_factory=set)  # of those, the ones nobody asked for but the others need
    partial: bool = False
    types: dict[UUID, str] = field(default_factory=dict)
    titles: dict[UUID, str] = field(default_factory=dict)  # of items, the target's where it has them
    named: dict[UUID, str] = field(default_factory=dict)  # the titles of contents


class _Reader:
    def __init__(self, ctx: Context, repository: dict[str, Any]) -> None:
        self.ctx, self.id = ctx, repository["id"]
        self.graph = Graph(repository["revisions"], lambda upto: versions.graph(ctx, self.id, upto))
        self.says = Says(lambda ids: versions.contents(ctx, self.id, ids))
        self.types: dict[UUID, str] = {}
        self.titles: dict[UUID, str] = {}
        self.named: dict[UUID, str] = {}
        self._trees: dict[UUID, Tree] = {}
        kind = versions.kind(repository["kind"]) or {"items": []}
        self._many = {t["type"]: {f["key"] for f in t["fields"] if f["many"]} for t in kind["items"]}

    def tree(self, revision: UUID) -> Tree:
        if revision not in self._trees:
            found = versions.tree(self.ctx, self.id, revision)["items"]
            self.types.update({x["id"]: x["type"] for x in found})
            self.titles.update({x["id"]: x["title"] for x in found})
            self.named.update({x["content"]: x["title"] for x in found})
            self._trees[revision] = Tree((x["id"], Node(x["content"], x["parent"])) for x in found)
        return self._trees[revision]

    def many(self, item: UUID) -> set[str]:
        return self._many.get(self.types.get(item, ""), set())

    def base(self, a: UUID, b: UUID, deep: int = 0) -> Tree:
        """What two revisions grew from. Where there are several, they are merged first: what only one of them had
        is not mistaken for a change."""
        first, *rest = self.graph.common(a, b)
        tree = self.tree(first)
        for other in rest if deep < DEEP else ():
            tree = trees.merge(self.base(first, other, deep + 1), tree, self.tree(other), self.says, self.many,
                               quiet=True).tree
        return tree

    def since(self, base: Tree, bases: list[UUID], a: UUID, b: UUID) -> Tree:
        """The base, with what was taken from one side into the other since then counted as settled."""
        behind = self.graph.behind
        for x in store().picks.of(self.id):
            crossed = any(behind(x.revision_id, into) and behind(x.source_id, out) for into, out in ((a, b), (b, a)))
            if crossed and not any(behind(x.revision_id, y) or behind(x.source_id, y) for y in bases):
                base = trees.over(base, self.tree(x.source_id), x.items)
        return base


def plan(ctx: Context, repository_id: Any, source: Any, target: Any = None, *, items: list[Any] | None = None,
         settled: list[dict[str, Any]] | None = None, seen: tuple[Any, Any] | None = None) -> Plan:
    """``items`` takes only the source's changes to these; ``settled`` is how conflicts are settled (see
    ``settle``); ``seen`` is where the person saw the source and the target. Nothing is saved."""
    repo = versions.repository(ctx, repository_id)
    into, out = versions.branch(ctx, repo["id"], target), versions.branch(ctx, repo["id"], source)
    if into["id"] == out["id"]:
        raise Rejected("source", "merging_same_branch")
    a, b = into["head"], out["head"]
    if seen is not None and (str(b), str(a)) != (str(seen[0]), str(seen[1])):
        raise Refused("merging_moved_on")
    if a is None or b is None:
        raise Refused("merging_nothing_new")
    read = _Reader(ctx, repo)
    bases = read.graph.common(a, b)
    if not bases:
        raise Refused("merging_unrelated")
    if b in bases:
        raise Refused("merging_nothing_new")
    base = read.since(read.base(a, b), bases, a, b)
    brought = read.tree(b)
    mine = read.tree(a)  # last, so titles are the target's
    every = trees.changes(base, brought)
    taken, also = every, set()
    if items is not None:
        asked = {_uuid(x, "items") for x in items}
        if not asked or not asked <= every:
            raise Rejected("items", "merging_not_changed")
        brought, taken = trees.only(base, brought, asked)
        also = taken - asked
    merged = trees.merge(base, mine, brought, read.says, read.many, settle(settled or []))
    return Plan(repo, into, out, bases, merged, read.says, taken=taken, also=also, partial=taken != every,
                types=read.types, titles=read.titles, named=read.named)


def holds(ctx: Context, repository_id: Any, revision: UUID, head: UUID) -> bool:
    """Is a revision's work wholly in another: is it that one, or behind it?"""
    return _Reader(ctx, versions.repository(ctx, repository_id)).graph.behind(revision, head)


def pick(ctx: Context, repository_id: Any, base: UUID, head: UUID, items: list[Any]) -> tuple[Tree, set[UUID], _Reader]:
    """``base`` with only the changes made to some items since, and those changes with the ones they need."""
    read = _Reader(ctx, versions.repository(ctx, repository_id))
    old, new = read.tree(base), read.tree(head)
    asked = {_uuid(x, "items") for x in items}
    if not asked or not asked <= trees.changes(old, new):
        raise Rejected("items", "merging_not_changed")
    return *trees.only(old, new, asked), read


def settle(given: list[dict[str, Any]]) -> trees.Settled:
    """``{"item", "part", "take"}`` each: a side (``target`` or ``source``), ``old`` for what was there before,
    ``both`` for a body, or ``value`` with a ``value`` of your own for a title, a body or a field."""
    if len(given) > MAX_SETTLED:
        raise Rejected("settled", "too_many")
    out: trees.Settled = {}
    for n, x in enumerate(given, start=1):
        if not isinstance(x, dict):
            raise Rejected(f"settled.{n}", "object_expected")
        part, take = x.get("part"), x.get("take")
        if not isinstance(part, str) or not isinstance(take, str) or (
                take not in (trees.TARGET, trees.SOURCE, trees.OLD, trees.BOTH, "value")) or (
                take == "value" and part in (trees.TITLE, trees.BODY) and not isinstance(x.get("value"), str)):
            raise Rejected(f"settled.{n}", "merging_settled_wrong")
        out[(_uuid(x.get("item"), f"settled.{n}"), part)] = (take, x.get("value"))
    return out


def _uuid(value: Any, name: str) -> UUID:
    try:
        return value if isinstance(value, UUID) else UUID(str(value))
    except ValueError:
        raise Rejected(name, "uuid_expected") from None


def merge(ctx: Context, repository_id: Any, source: Any, target: Any = None, *, source_seen: Any, target_seen: Any,
          items: list[Any] | None = None, settled: list[dict[str, Any]] | None = None, message: str = "",
          manager: bool = False) -> tuple[Plan, dict[str, Any]]:
    """Merge, and answer the plan and the target's new revision. Both branches must still be where the person saw
    them, and every conflict settled."""
    found = plan(ctx, repository_id, source, target, items=items, settled=settled,
                 seen=(source_seen, target_seen))
    if found.merged.open:
        raise Refused("merging_unsettled")
    if found.partial and not found.merged.changed:
        raise Refused("merging_nothing_new")
    tree, blended = found.merged.tree, found.says.blended
    made = versions.put(
        ctx, found.repository["id"],
        [{"id": x, "parent": tree.nodes[x].parent,
          "content": blended.get(tree.nodes[x].content, tree.nodes[x].content)} for x in tree.walk()],
        branch=found.target["id"], seen=found.target["head"], merged=None if found.partial else found.source["head"],
        message=message, manager=manager)
    if found.partial:
        store().picks.add(Picked(id=new_id(), repository_id=found.repository["id"], revision_id=made["id"],
                                 source_id=found.source["head"], items=sorted(found.taken, key=str),
                                 created_at=now()))
    ctx.emit(BranchMerged(revision=made["id"], repository=found.repository["id"], container=ctx.container.id,
                          kind=found.repository["kind"], source=found.source["id"], target=found.target["id"],
                          partial=found.partial, person=ctx.actor.id))
    return found, made
