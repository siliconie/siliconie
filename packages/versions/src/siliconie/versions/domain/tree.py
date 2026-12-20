"""One revision's tree while it is read or changed, and how trees are compared and packed.

Siblings are ordered by rank. Ranks have gaps, so an item placed between two others changes only itself, until a gap
is used up and those siblings are numbered afresh."""
from __future__ import annotations

import hashlib
import json
from bisect import bisect_left
from collections.abc import Iterator
from math import isqrt
from uuid import UUID

from . import entities as e
from .entities import Entries, Entry
from .errors import Rejected

GAP = 1 << 20


class Tree:
    def __init__(self, entries: Entries | None = None) -> None:
        self.entries: Entries = dict(entries or {})
        self._under: dict[UUID | None, list[UUID]] = {}
        for i, x in self.entries.items():
            self._under.setdefault(x.parent, []).append(i)
        for ids in self._under.values():
            ids.sort(key=lambda i: (self.entries[i].rank, i))

    def __contains__(self, item: object) -> bool:
        return item in self.entries

    def __len__(self) -> int:
        return len(self.entries)

    def children(self, parent: UUID | None) -> list[UUID]:
        return list(self._under.get(parent, ()))

    def walk(self, under: UUID | None = None) -> Iterator[tuple[UUID, int]]:
        """Every item below ``under`` in reading order, with its depth there (1 for a child)."""
        stack = [(i, 1) for i in reversed(self._under.get(under, ()))]
        while stack:
            item, depth = stack.pop()
            yield item, depth
            stack.extend((i, depth + 1) for i in reversed(self._under.get(item, ())))

    def inside(self, item: UUID | None, above: UUID) -> bool:
        """Is ``item`` the item ``above``, or somewhere below it?"""
        while item is not None:
            if item == above:
                return True
            item = self.entries[item].parent
        return False

    # -- changing -------------------------------------------------------------------------------------------------
    def insert(self, item: UUID, content: UUID, parent: UUID | None, index: int | None = None) -> None:
        """Put a new item under ``parent``, before the sibling now at ``index``; last without one."""
        siblings = self._under.setdefault(parent, [])
        at = len(siblings) if index is None else min(index, len(siblings))
        before = self.entries[siblings[at - 1]].rank if at > 0 else None
        after = self.entries[siblings[at]].rank if at < len(siblings) else None
        siblings.insert(at, item)
        if before is None:
            rank = 0 if after is None else after - GAP
        elif after is None:
            rank = before + GAP
        else:
            rank = (before + after) // 2
        self.entries[item] = Entry(content, parent, rank)
        if rank == before:  # no room left between the two
            for n, sibling in enumerate(siblings):
                self.entries[sibling] = self.entries[sibling]._replace(rank=n * GAP)

    def put(self, item: UUID, content: UUID) -> None:
        self.entries[item] = self.entries[item]._replace(content=content)

    def move(self, item: UUID, parent: UUID | None, index: int | None = None) -> None:
        """``index`` counts the siblings without the item."""
        if parent is not None and self.inside(parent, item):
            raise Rejected("parent", "versions_inside_itself")
        was = self.entries[item]
        self._under[was.parent].remove(item)
        self.insert(item, was.content, parent, index)

    def remove(self, item: UUID) -> list[UUID]:
        """Take out an item and everything below it."""
        gone = [item, *(i for i, _ in self.walk(item))]
        self._under[self.entries[item].parent].remove(item)
        for i in gone:
            del self.entries[i]
            self._under.pop(i, None)
        return gone

    def lift(self, item: UUID) -> list[UUID]:
        """Take out an item and leave its children in its place. Answers the children."""
        parent, kids = self.entries[item].parent, self.children(item)
        at = self._under[parent].index(item)
        for n, kid in enumerate(kids):
            self.move(kid, parent, at + n)
        self.remove(item)
        return kids

    def arranged(self, items: list[tuple[UUID, UUID, UUID | None]]) -> Tree:
        """A tree of these (item, content, parent), parents before what is under them and siblings in order. Items
        that keep their place among their siblings keep their rank."""
        order: dict[UUID | None, list[UUID]] = {}
        known: set[UUID] = set()
        contents = {}
        for item, content, parent in items:
            if item in known or (parent is not None and parent not in known):
                raise Rejected("items", "invalid")
            known.add(item)
            contents[item] = content
            order.setdefault(parent, []).append(item)
        stay: Entries = {}
        for parent, ids in order.items():
            here = [i for i in ids if i in self.entries and self.entries[i].parent == parent]
            kept = _kept([self.entries[i].rank for i in here])
            stay.update({i: self.entries[i]._replace(content=contents[i]) for n, i in enumerate(here) if n in kept})
        out = Tree(stay)
        for parent, ids in order.items():
            for n, item in enumerate(ids):
                if item not in out:
                    out.insert(item, contents[item], parent, n)
        return out

    # -- checking -------------------------------------------------------------------------------------------------
    def check(self) -> None:
        if len(self) > e.MAX_ITEMS:
            raise Rejected("changes", "versions_too_many_items")
        if max((depth for _, depth in self.walk()), default=0) > e.MAX_DEPTH:
            raise Rejected("changes", "versions_too_deep")

    def hash(self) -> str:
        """The same for the same items, content and order, whatever the ranks."""
        rows = [(i.hex, x.content.hex, x.parent.hex if x.parent else "") for i, x in
                ((i, self.entries[i]) for i, _ in self.walk())]
        return hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest()


# -- comparing ------------------------------------------------------------------------------------------------------
def _kept(ranks: list[int]) -> set[int]:
    """The places of a longest run that only rises: the items that did not move."""
    tails: list[int] = []
    at: list[int] = []
    back: list[int] = []
    for n, rank in enumerate(ranks):
        k = bisect_left(tails, rank)
        back.append(at[k - 1] if k else -1)
        if k == len(tails):
            tails.append(rank)
            at.append(n)
        else:
            tails[k], at[k] = rank, n
    out, n = set(), at[-1] if at else -1
    while n >= 0:
        out.add(n)
        n = back[n]
    return out


def compare(old: Tree, new: Tree) -> dict[UUID, list[str]]:
    """What happened to each item between two trees, in the new tree's reading order, with the removed ones last. Of
    siblings put in another order, the fewest that explain it are said to have moved."""
    moved: set[UUID] = set()
    for parent in {x.parent for x in new.entries.values()}:
        was = {i: n for n, i in enumerate(old.children(parent))}
        both = [i for i in new.children(parent) if i in was]
        kept = _kept([was[i] for i in both])
        moved |= {i for n, i in enumerate(both) if n not in kept}
    out: dict[UUID, list[str]] = {}
    for item, _ in new.walk():
        now, before = new.entries[item], old.entries.get(item)
        if before is None:
            out[item] = [e.ADDED]
            continue
        how = [e.EDITED] if now.content != before.content else []
        if now.parent != before.parent or item in moved:
            how.append(e.MOVED)
        if how:
            out[item] = how
    out.update({item: [e.REMOVED] for item, _ in old.walk() if item not in new})
    return out


# -- packing --------------------------------------------------------------------------------------------------------
def difference(snapshot: Entries, entries: Entries) -> dict[UUID, Entry | None]:
    """What turns the snapshot into ``entries``: new or changed entries, and None for the ones gone."""
    out: dict[UUID, Entry | None] = {i: x for i, x in entries.items() if snapshot.get(i) != x}
    out.update({i: None for i in snapshot if i not in entries})
    return out


def apply(snapshot: Entries, changes: dict[UUID, Entry | None]) -> Entries:
    out = dict(snapshot)
    for i, x in changes.items():
        if x is None:
            out.pop(i, None)
        else:
            out[i] = x
    return out


def worth_a_snapshot(changes: int, items: int) -> bool:
    """Differences grow with every revision kept against one snapshot, so past about the square root of the tree it
    takes less room to start from a new one."""
    return changes > max(32, isqrt(2 * items))
