"""Merging two trees that grew from a common one.

The **target** is the branch that takes the work in, the **source** the one it comes from, and the **base** what both
grew from. What only one side changed is taken as it is. What both changed in their own way is a **conflict**, told
for the smallest part it is about: an item's title, one field, its body, its place, or whether it stays at all."""
from __future__ import annotations

from bisect import bisect_left
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from typing import Any, NamedTuple
from uuid import UUID, uuid4

from . import texts
from .errors import Rejected

TARGET, SOURCE, BOTH, OLD = "target", "source", "both", "old"
TITLE, BODY, PLACE, REMOVED = "title", "body", "place", "removed"
FIELD = "fields."  # and the field's key
ADDED, EDITED, MOVED = "added", "edited", "moved"
NOTHING: dict[str, Any] = {"title": "", "body": "", "fields": {}}


class Node(NamedTuple):
    content: UUID
    parent: UUID | None


class Tree:
    """Items with their content and parent, and the order of each parent's children."""

    def __init__(self, nodes: Iterable[tuple[UUID, Node]] = ()) -> None:
        """In reading order, or at least siblings in order."""
        self.nodes: dict[UUID, Node] = dict(nodes)
        self.kids: dict[UUID | None, list[UUID]] = {}
        for item, node in self.nodes.items():
            self.kids.setdefault(node.parent, []).append(item)

    def __contains__(self, item: object) -> bool:
        return item in self.nodes

    def under(self, parent: UUID | None) -> list[UUID]:
        return self.kids.get(parent, [])

    def walk(self) -> Iterator[UUID]:
        stack = list(reversed(self.under(None)))
        while stack:
            item = stack.pop()
            yield item
            stack.extend(reversed(self.under(item)))


class Says:
    """What contents say, read when needed and kept; and contents blended here, which have an id of their own until
    they are saved."""

    def __init__(self, read: Callable[[list[UUID]], dict[UUID, dict[str, Any]]]) -> None:
        self._read, self._known = read, {}
        self.blended: dict[UUID, dict[str, Any]] = {}

    def want(self, ids: Iterable[UUID]) -> None:
        missing = list({i for i in ids if i not in self._known})
        if missing:
            self._known.update(self._read(missing))

    def __getitem__(self, content: UUID) -> dict[str, Any]:
        self.want([content])
        return self._known[content]

    def blend(self, value: dict[str, Any]) -> UUID:
        key = uuid4()
        self._known[key] = self.blended[key] = value
        return key


@dataclass
class Conflict:
    """``old``, ``target`` and ``source`` are the part in each: text, a field's value, a parent's id, or whether the
    item is still there. ``take`` is how it was settled: a side, ``both`` for a body, ``value``, or empty."""

    item: UUID
    part: str
    old: Any
    target: Any
    source: Any
    take: str = ""
    clashes: list[texts.Clash] = field(default_factory=list)  # of a body
    because: list[UUID] = field(default_factory=list)  # of a removed item: what the other side put under it


@dataclass
class Merged:
    tree: Tree
    conflicts: list[Conflict]
    changed: dict[UUID, list[str]]  # what it does to the target

    @property
    def open(self) -> list[Conflict]:
        return [c for c in self.conflicts if not c.take]


Settled = dict[tuple[UUID, str], tuple[str, Any]]  # (item, part) -> (take, value)


def _kept(places: list[int]) -> set[int]:
    """The indexes of a longest run that only rises: what did not move."""
    tails: list[int] = []
    at: list[int] = []
    back: list[int] = []
    for n, place in enumerate(places):
        k = bisect_left(tails, place)
        back.append(at[k - 1] if k else -1)
        tails[k:k + 1], at[k:k + 1] = [place], [n]
    out, n = set(), at[-1] if at else -1
    while n >= 0:
        out.add(n)
        n = back[n]
    return out


def _shuffled(base: Tree, side: Tree, parent: UUID | None) -> set[UUID]:
    """The children a side put in another place among the siblings they had before."""
    was = {item: n for n, item in enumerate(base.under(parent))}
    both = [item for item in side.under(parent) if item in was]
    kept = _kept([was[item] for item in both])
    return {item for n, item in enumerate(both) if n not in kept}


def _ordered(here: list[UUID], there: list[UUID], coming: set[UUID]) -> list[UUID]:
    """``here`` with the ``coming`` items put in, each after the sibling it follows ``there``."""
    stay = [x for x in here if x not in coming]
    known, anchors = set(there), set(stay)
    after: dict[UUID | None, list[UUID]] = {}
    last: UUID | None = None
    for item in there:
        if item in coming:
            after.setdefault(last, []).append(item)
        elif item in anchors:
            last = item
    out: list[UUID] = []
    last = None
    for item in stay:
        if item in known:  # what was added here at the same spot goes first
            out += after.get(last, [])
            last = item
        out.append(item)
    return out + after.get(last, [])


def _loop(parents: dict[UUID, UUID | None]) -> list[UUID]:
    """Items that are each under the next, round and round; none when all is well."""
    fine: set[UUID] = set()
    for start in parents:
        path: list[UUID] = []
        on: set[UUID] = set()
        item: UUID | None = start
        while item is not None and item not in fine and item in parents:
            if item in on:
                return path[path.index(item):]
            path.append(item)
            on.add(item)
            item = parents[item]
        fine |= on
    return []


class _Merge:
    def __init__(self, base: Tree, target: Tree, source: Tree, says: Says, many: Callable[[UUID], set[str]],
                 settled: Settled, quiet: bool) -> None:
        self.base, self.target, self.source, self.says, self.many = base, target, source, says, many
        self.settled, self.quiet = settled, quiet
        self.conflicts: dict[tuple[UUID, str], Conflict] = {}
        self.content: dict[UUID, UUID] = {}
        self.parent: dict[UUID, UUID | None] = {}
        self.forced: set[UUID] = set()  # items that stay whatever is above them
        self.sent_back: set[UUID] = set()

    def clash(self, item: UUID, part: str, old: Any, target: Any, source: Any, **more: Any) -> str:
        """Note a conflict and answer how it is settled: a side, ``value``, or empty. Two bases merged for a third
        merge settle on what was there before, so a later conflict is told and not hidden."""
        found = self.conflicts.get((item, part))
        if found is None:
            take = OLD if self.quiet else self.settled.get((item, part), ("", None))[0]
            allowed = {TARGET, SOURCE, OLD, *(("both", "value") if part == BODY else ()),
                       *(("value",) if part == TITLE or part.startswith(FIELD) else ())}
            if take and take not in allowed:
                raise Rejected("settled", "merging_settled_wrong")
            found = self.conflicts[(item, part)] = Conflict(item, part, old, target, source, take, **more)
        return found.take

    # -- which items stay, and under what -------------------------------------------------------------------------
    def stay(self) -> None:
        for item in dict.fromkeys([*self.target.nodes, *self.source.nodes]):
            b, t, s = (x.nodes.get(item) for x in (self.base, self.target, self.source))
            if t is not None and s is not None:
                self.parent[item] = self._place(item, b, t, s)
                continue
            kept = t or s
            if b is None:  # new on one side
                self._keep(item, kept)
            elif kept != b:  # removed on one side, changed on the other
                take = self.clash(item, REMOVED, True, t is not None, s is not None)
                if take != (SOURCE if s is None else TARGET):
                    self._keep(item, b if take == OLD else kept)
                    self.forced.add(item)

    def _keep(self, item: UUID, node: Node) -> None:
        self.parent[item], self.content[item] = node.parent, node.content

    def _place(self, item: UUID, b: Node | None, t: Node, s: Node) -> UUID | None:
        if t.parent == s.parent or (b is not None and s.parent == b.parent):
            return t.parent
        if b is not None and t.parent == b.parent:
            return s.parent
        take = self.clash(item, PLACE, b.parent if b else None, t.parent, s.parent)
        return s.parent if take == SOURCE else b.parent if take == OLD and b else t.parent

    def hold_together(self) -> None:
        """Nothing may be left under an item that went, or under itself."""
        pinned: set[UUID] = set()
        while True:
            lost = next((x for x, p in self.parent.items() if p is not None and p not in self.parent), None)
            if lost is not None:
                self._homeless(lost)
                continue
            loop = _loop(self.parent)
            if not loop:
                return
            self._unloop(loop, pinned)

    def _homeless(self, item: UUID) -> None:
        """The item's parent went. Keep the parent after all, or let the item go with it."""
        gone = self.parent[item]
        missing, other = (self.target, self.source) if gone not in self.target else (self.source, self.target)
        if gone not in other:  # only what both bases had; keep the item, at the top
            self.parent[item] = None
            return
        if item not in self.forced:
            take = self.clash(gone, REMOVED, True, gone in self.target, gone in self.source)
            because = self.conflicts[(gone, REMOVED)].because
            if item not in because:
                because.append(item)
            if take == (TARGET if missing is self.target else SOURCE):
                self._let_go(item, missing)
                return
        self._keep(gone, other.nodes[gone])
        self.forced.add(gone)

    def _let_go(self, item: UUID, side: Tree) -> None:
        """An item and what is under it go, or go back to where the side that removed their parent has them."""
        falling = [item]
        while falling:
            x = falling.pop()
            if x in side:
                self.parent[x] = None if x in self.sent_back else side.nodes[x].parent
                self.sent_back.add(x)
                continue
            falling += [y for y, p in self.parent.items() if p == x]
            self.parent.pop(x, None)
            self.content.pop(x, None)

    def _unloop(self, loop: list[UUID], pinned: set[UUID]) -> None:
        """Each side moved something under what the other moved. Told once, for an item the source moved."""
        moved = sorted((x for x in loop if x in self.target and self.parent[x] != self.target.nodes[x].parent
                        and x not in pinned), key=str)
        if not moved:
            self.parent[min(loop, key=str)] = None
            return
        item = moved[0]
        was = self.base.nodes.get(item)
        take = self.clash(item, PLACE, was.parent if was else None, self.target.nodes[item].parent, self.parent[item])
        if take == SOURCE:
            for x in loop:
                if x in self.source and self.parent[x] != self.source.nodes[x].parent:
                    self.parent[x] = self.source.nodes[x].parent
                pinned.add(x)
        else:
            self.parent[item] = self.target.nodes[item].parent
            pinned.add(item)

    # -- what they say --------------------------------------------------------------------------------------------
    def say(self) -> None:
        both = [x for x in self.parent if x not in self.content]
        blend = []
        for item in both:
            b, t, s = (x.nodes[item].content if item in x else None for x in (self.base, self.target, self.source))
            if t == s or s == b:
                self.content[item] = t
            elif t == b:
                self.content[item] = s
            else:
                blend.append((item, b, t, s))
        self.says.want(x for _, *ids in blend for x in ids if x is not None)
        for item, b, t, s in blend:
            made = self._blend(item, self.says[b] if b else NOTHING, self.says[t], self.says[s])
            same = next((x for x in (t, s, b) if x and all(self.says[x][k] == made[k] for k in made)), None)
            self.content[item] = same or self.says.blend(made)

    def _blend(self, item: UUID, b: dict[str, Any], t: dict[str, Any], s: dict[str, Any]) -> dict[str, Any]:
        many = self.many(item)
        fields = {}
        for key in dict.fromkeys([*t["fields"], *s["fields"]]):
            old, mine, theirs = (x["fields"].get(key) for x in (b, t, s))
            if key in many and all(x is None or isinstance(x, list) for x in (old, mine, theirs)):
                found: Any = _listed(old or [], mine or [], theirs or [])
            else:
                found = self._one(item, FIELD + key, old, mine, theirs)
            if found not in (None, "", []):
                fields[key] = found
        return {"title": self._one(item, TITLE, b["title"], t["title"], s["title"]),
                "body": self._body(item, b["body"], t["body"], s["body"]), "fields": fields}

    def _one(self, item: UUID, part: str, old: Any, target: Any, source: Any) -> Any:
        if target == source or source == old:
            return target
        if target == old:
            return source
        take = self.clash(item, part, old, target, source)
        if take == "value":
            return self.settled[(item, part)][1]
        return {SOURCE: source, OLD: old}.get(take, target)

    def _body(self, item: UUID, old: str, target: str, source: str) -> str:
        if target == source or source == old:
            return target
        if target == old:
            return source
        parts = texts.merge(old, target, source)
        clashes = [x for x in parts if isinstance(x, texts.Clash)]
        take = self.clash(item, BODY, old, target, source, clashes=clashes) if clashes else ""
        if take == "value":
            return self.settled[(item, BODY)][1]
        return texts.whole(parts, take or TARGET)

    # -- putting it together --------------------------------------------------------------------------------------
    def tree(self) -> tuple[Tree, set[UUID]]:
        """The merged tree, and the items the source moved."""
        under: dict[UUID | None, list[UUID]] = {}
        for item, parent in self.parent.items():
            under.setdefault(parent, []).append(item)
        shifted: set[UUID] = set()
        nodes: list[tuple[UUID, Node]] = []
        for parent, items in under.items():
            members = set(items)
            here = [x for x in self.target.under(parent) if x in members]
            there = [x for x in self.source.under(parent) if x in members]
            moved = _shuffled(self.base, self.source, parent) - _shuffled(self.base, self.target, parent)
            coming = (members - set(here)) | (moved & members & set(there))
            order = _ordered(here, there, coming)
            order += [x for x in items if x in coming and x not in there]  # put here by neither: last
            at = {x: n for n, x in enumerate(here)}
            stayed = [x for x in order if x in at]
            kept = _kept([at[x] for x in stayed])
            shifted |= {x for n, x in enumerate(stayed) if n not in kept}
            nodes += [(x, Node(self.content[x], parent)) for x in order]
        loose = Tree(nodes)
        return Tree((x, loose.nodes[x]) for x in loose.walk()), shifted


def _listed(old: list[Any], target: list[Any], source: list[Any]) -> list[Any]:
    """A list of values: what either side added is in, what either took out is gone."""
    kept = [x for x in target if x in source or x not in old]
    return kept + [x for x in source if x not in target and x not in old]


def merge(base: Tree, target: Tree, source: Tree, says: Says, many: Callable[[UUID], set[str]],
          settled: Settled | None = None, *, quiet: bool = False) -> Merged:
    """Bring the source's changes into the target. ``many`` says which of an item's fields are lists of values.
    Conflicts not settled show the target's part in the answer, and keep the item where one side removed it;
    ``quiet`` settles all on what was there before."""
    m = _Merge(base, target, source, says, many, settled or {}, quiet)
    m.stay()
    m.hold_together()
    m.say()
    tree, shifted = m.tree()
    changed: dict[UUID, list[str]] = {}
    for item, node in tree.nodes.items():
        was = target.nodes.get(item)
        if was is None:
            changed[item] = [ADDED]
            continue
        how = [EDITED] if node.content != was.content else []
        if node.parent != was.parent or item in shifted:
            how.append(MOVED)
        if how:
            changed[item] = how
    changed.update({item: [REMOVED] for item in target.walk() if item not in tree})
    conflicts = [c for c in m.conflicts.values() if c.part == REMOVED or c.item in tree]
    return Merged(tree, conflicts, changed)


# -- taking only some changes ---------------------------------------------------------------------------------------
def changes(base: Tree, side: Tree) -> set[UUID]:
    """The items a side added, edited, moved or removed."""
    out = {x for x in {*base.nodes, *side.nodes} if base.nodes.get(x) != side.nodes.get(x)}
    for parent in side.kids:
        out |= _shuffled(base, side, parent)
    return out


def only(base: Tree, source: Tree, chosen: Iterable[UUID]) -> tuple[Tree, set[UUID]]:
    """The source as if it had made only the chosen changes, and those changes with the ones they cannot do without:
    a new item's new parent, and everything that was under an item that went."""
    wanted, may = set(chosen), changes(base, source)
    queue = list(wanted)
    while True:
        while queue:
            item = queue.pop()
            node = source.nodes.get(item)
            needed = base.under(item) if node is None else [node.parent] if node.parent not in base else []
            for x in needed:
                if x is not None and x not in wanted:
                    wanted.add(x)
                    queue.append(x)
        nodes = {x: n for x, n in base.nodes.items() if x not in wanted}
        nodes.update({x: source.nodes[x] for x in wanted if x in source})
        # moves that only work together
        queue = [x for x in _loop({x: n.parent for x, n in nodes.items()}) if x in may and x not in wanted]
        if not queue:
            break
        wanted.update(queue)
    out: list[tuple[UUID, Node]] = []
    for parent in dict.fromkeys(n.parent for n in nodes.values()):
        here = [x for x in base.under(parent) if x in nodes and nodes[x].parent == parent]
        there = [x for x in source.under(parent) if x in nodes and nodes[x].parent == parent]
        coming = {x for x in there if x in wanted} & (set(there) - set(here) | _shuffled(base, source, parent))
        out += [(x, nodes[x]) for x in _ordered(here, there, coming)]
    return Tree(out), wanted


def over(base: Tree, then: Tree, items: Iterable[UUID]) -> Tree:
    """The base once some of a side's changes were taken in already: those items count as they were then."""
    nodes = dict(base.nodes)
    for item in items:
        if item in then:
            nodes[item] = then.nodes[item]
        else:
            nodes.pop(item, None)
    order = [x for parent in dict.fromkeys(n.parent for n in nodes.values())
             for x in _ordered([i for i in base.under(parent) if i in nodes and nodes[i].parent == parent],
                               [i for i in then.under(parent) if i in nodes and nodes[i].parent == parent],
                               {i for i in items if i in nodes and nodes[i].parent == parent and i in then})]
    return Tree((x, nodes[x]) for x in order)
