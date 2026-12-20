"""Saving changes as a revision, and going back to an earlier one.

A change is ``{"op": ...}`` with:

- ``add``: ``type``, ``title``, ``body``, ``fields``, and where (below). ``ref`` names it for later changes.
- ``update``: ``item`` and any of ``title``, ``body``, ``fields``. Only the fields given change; null empties one.
- ``move``: ``item`` and where.
- ``remove``: ``item``; with items under it, ``children`` says ``remove`` or ``keep`` (they take its place).
- ``restore``: ``item`` and ``revision``: it says what it said then. One that was removed comes back with what was
  under it, where it was.

Where: ``parent`` (null for the top) and ``after``, a sibling it follows, or null for first. Without ``after`` it goes
last; a move without ``parent`` stays under the same one."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import content as c
from ..domain import entities as e
from ..domain.errors import Refused, Rejected
from ..domain.tree import Tree, compare
from . import repositories
from .events import RevisionSaved
from .ports import Kind, files, now, store

ANY: Any = object()
KEYS = {
    "add": {"type", "title", "body", "fields", "parent", "after", "ref"},
    "update": {"item", "title", "body", "fields"},
    "move": {"item", "parent", "after"},
    "remove": {"item", "children"},
    "restore": {"item", "revision"},
}
UNSAVED = UUID(int=0)  # stands for content that is still being written


@dataclass
class _Writing:
    """An item as the changes so far leave it."""

    title: Any
    body: Any
    fields: dict[str, Any]
    change: Any  # the last change to it, to name in an error


class _Draft:
    def __init__(self, ctx: Context, repo: e.Repository, kind: Kind, tree: Tree) -> None:
        self.ctx, self.repo, self.kind, self.tree = ctx, repo, kind, tree
        self.types = {t.key: t for t in kind.items}
        self.refs: dict[str, UUID] = {}
        self.added: dict[UUID, e.Item] = {}
        self.known: dict[UUID, str] = {}  # item -> type
        self.writing: dict[UUID, _Writing] = {}
        self.placed: dict[UUID, Any] = {}  # items put somewhere, by which change
        self.old: dict[str, Tree] = {}  # trees restored from
        self.given = "changes"  # what errors call the things given

    # -- what a change names --------------------------------------------------------------------------------------
    def _id(self, value: Any, field: str) -> UUID:
        if isinstance(value, str) and value in self.refs:
            return self.refs[value]
        try:
            return UUID(str(value))
        except ValueError:
            raise Rejected(field, "unknown") from None

    def _item(self, value: Any, field: str = "item") -> UUID:
        found = self._id(value, field)
        if found not in self.tree:
            raise Rejected(field, "unknown")
        return found

    def _where(self, change: dict[str, Any], moving: UUID | None = None) -> tuple[UUID | None, int | None]:
        if moving is not None and "parent" not in change:
            parent = self.tree.entries[moving].parent
        else:
            parent = None if change.get("parent") is None else self._item(change["parent"], "parent")
        if "after" not in change:
            return parent, None
        if change["after"] is None:
            return parent, 0
        after = self._item(change["after"], "after")
        siblings = [i for i in self.tree.children(parent) if i != moving]
        if after not in siblings:
            raise Rejected("after", "versions_not_a_sibling")
        return parent, siblings.index(after) + 1

    @staticmethod
    def _given(change: dict[str, Any]) -> dict[str, Any]:
        given = change.get("fields")
        if given is None:
            return {}
        if not isinstance(given, dict):
            raise Rejected("fields", "object_expected")
        return given

    # -- the changes ----------------------------------------------------------------------------------------------
    def apply(self, n: int, change: Any) -> None:
        if not isinstance(change, dict):
            raise Rejected("op", "object_expected")
        op = change.get("op")
        if not isinstance(op, str) or op not in KEYS:
            raise Rejected("op", "versions_unknown_change")
        for key in change:
            if key != "op" and key not in KEYS[op]:
                raise Rejected(str(key)[:60], "unknown_field")
        getattr(self, f"_{op}")(n, change)

    def _add(self, n: int, change: dict[str, Any]) -> None:
        if not isinstance(change.get("type"), str) or change["type"] not in self.types:
            raise Rejected("type", "versions_item_type_unknown")
        parent, index = self._where(change)
        item, ref = new_id(), change.get("ref")
        if ref is not None:
            if not isinstance(ref, str) or not ref or len(ref) > 60 or ref in self.refs:
                raise Rejected("ref", "invalid")
            self.refs[ref] = item
        self.tree.insert(item, UNSAVED, parent, index)
        self.added[item] = e.Item(id=item, repository_id=self.repo.id, type=change["type"])
        self.known[item] = change["type"]
        self.writing[item] = _Writing(change.get("title"), change.get("body"), dict(self._given(change)), n)
        self.placed[item] = n

    def _update(self, n: int, change: dict[str, Any]) -> None:
        item = self._item(change.get("item"))
        given = self._given(change)
        if item not in self.writing:
            now_ = store().contents.get(self.tree.entries[item].content)
            self.writing[item] = _Writing(now_.title, now_.body, dict(now_.fields), n)
        writing = self.writing[item]
        writing.change = n
        if "title" in change:
            writing.title = change["title"]
        if "body" in change:
            writing.body = change["body"]
        writing.fields.update(given)

    def _move(self, n: int, change: dict[str, Any]) -> None:
        item = self._item(change.get("item"))
        parent, index = self._where(change, item)
        self.tree.move(item, parent, index)
        self.placed[item] = n

    def _remove(self, n: int, change: dict[str, Any]) -> None:
        item, children = self._item(change.get("item")), change.get("children")
        if children not in (None, "remove", "keep"):
            raise Rejected("children", "unknown")
        if children is None and self.tree.children(item):
            raise Rejected("children", "versions_has_children")
        if children == "keep":
            self.placed.update({kid: n for kid in self.tree.lift(item)})
        else:
            self.tree.remove(item)

    def _restore(self, n: int, change: dict[str, Any]) -> None:
        item, named = self._id(change.get("item"), "item"), str(change.get("revision") or "")
        if named not in self.old:
            try:
                then = repositories.revision_at(self.repo, named) if named else None
            except Refused:
                then = None
            if then is None:
                raise Rejected("revision", "unknown")
            self.old[named] = Tree(store().revisions.entries(then.id))
        old = self.old[named]
        if item not in old:
            raise Rejected("item", "versions_not_there_then")
        if item in self.tree:
            self.writing.pop(item, None)
            self.tree.put(item, old.entries[item].content)
            return
        parent = old.entries[item].parent
        while parent is not None and parent not in self.tree:
            parent = old.entries[parent].parent
        self._bring(old, item, parent, n)

    def _bring(self, old: Tree, item: UUID, parent: UUID | None, n: int) -> None:
        """Put back an item and what was under it, after the nearest sibling before it that is still there."""
        before = old.children(old.entries[item].parent)
        here = self.tree.children(parent)
        index = next((here.index(i) + 1 for i in reversed(before[:before.index(item)]) if i in here), 0)
        self.tree.insert(item, old.entries[item].content, parent, index)
        self.placed[item] = n
        for below, _ in list(old.walk(item)):
            if below not in self.tree and old.entries[below].parent in self.tree:
                self.tree.insert(below, old.entries[below].content, old.entries[below].parent)
                self.placed[below] = n

    # -- finishing ------------------------------------------------------------------------------------------------
    def _know(self, ids: list[UUID]) -> None:
        missing = [i for i in ids if i not in self.known]
        if missing:
            self.known.update(store().items.types(self.repo.id, missing))

    def finish(self) -> list[e.Content]:
        """Check what was written and where things are, and answer the new contents."""
        self.writing = {i: w for i, w in self.writing.items() if i in self.tree}
        self.added = {i: x for i, x in self.added.items() if i in self.tree}
        self._know(list(self.writing))
        made = {}
        for item, w in self.writing.items():
            try:
                made[item] = self._content(item, w)
            except Rejected as exc:
                raise Rejected(f"{self.given}.{w.change}.{exc.field}", exc.code) from None
        same = store().contents.same([(i, x.hash) for i, x in made.items() if i not in self.added])
        for item, x in made.items():
            self.tree.put(item, same.get((item, x.hash), x.id))
        new = [x for item, x in made.items() if (item, x.hash) not in same]
        self._files(new)
        self._places()
        self.tree.check()
        return new

    def _content(self, item: UUID, w: _Writing) -> e.Content:
        item_type = self.types.get(self.known.get(item, ""))
        if item_type is None:
            raise Rejected("item", "versions_item_type_unknown")
        title = c.text(w.title, "title", e.MAX_TITLE, required=True)
        body = c.text(w.body, "body", e.MAX_BODY, lines=True)
        if body and not item_type.body:
            raise Rejected("body", "versions_no_body")
        title, body, fields = self.kind.clean(item_type.key, title, body, c.fields(item_type, w.fields))
        return e.Content(id=new_id(), repository_id=self.repo.id, item_id=item, title=title, body=body, fields=fields,
                         files=c.files(item_type, fields), hash=c.digest(title, body, fields), created_at=now())

    def _files(self, new: list[e.Content]) -> None:
        checked: set[str] = set()
        for x in new:
            for file_id in x.files:
                if file_id not in checked and not files().ready(self.ctx, file_id):
                    raise Rejected(f"{self.given}.{self.writing[x.item_id].change}.fields", "versions_file_unknown")
                checked.add(file_id)

    def _places(self) -> None:
        placed = {i: (n, self.tree.entries[i].parent) for i, n in self.placed.items() if i in self.tree}
        self._know([*placed, *(parent for _, parent in placed.values() if parent)])
        for item, (n, parent) in placed.items():
            item_type = self.types.get(self.known.get(item, ""))
            over = self.known.get(parent, "") if parent else ""
            if item_type is not None and item_type.under is not None and over not in item_type.under:
                raise Rejected(f"{self.given}.{n}.parent", "versions_wrong_place")


def save(ctx: Context, repository_id: Any, changes: list[Any], *, branch: Any = None, seen: Any = ANY,
         message: str = "", manager: bool = False) -> tuple[e.Revision, dict[str, UUID]]:
    """Save changes on a branch, all or none, and answer the revision and the ids of the items added by ``ref``.
    ``seen`` is the revision the person was looking at, or None for an empty branch."""
    repo, kind = repositories.opened(ctx, repository_id)
    line = repositories.writable(repo, branch, manager)
    _current(line, seen)
    if not changes:
        raise Rejected("changes", "required")
    if len(changes) > e.MAX_CHANGES:
        raise Rejected("changes", "too_many")
    message = c.text(message, "message", e.MAX_MESSAGE, lines=True)
    s = store()
    before = _tree(line.head_id)
    draft = _Draft(ctx, repo, kind, Tree(before.entries))
    for n, change in enumerate(changes, start=1):
        try:
            draft.apply(n, change)
        except Rejected as exc:
            raise Rejected(f"changes.{n}.{exc.field}", exc.code) from None
    contents = draft.finish()
    s.items.add(list(draft.added.values()))
    s.contents.add(contents)
    made = write(ctx, repo, line, before, draft.tree, how=e.SAVE, message=message)
    return made, {ref: i for ref, i in draft.refs.items() if i in draft.tree}


def put(ctx: Context, repository_id: Any, items: list[dict[str, Any]], *, branch: Any = None, seen: Any = ANY,
        merged: Any = None, how: str = e.MERGE, message: str = "", manager: bool = False) -> e.Revision:
    """Make a whole tree, put together by another package, the branch's next revision. ``merged`` is the revision of
    another branch that is wholly in it. An item the repository never had comes with its ``type``."""
    repo, kind = repositories.opened(ctx, repository_id)
    line = repositories.writable(repo, branch, manager)
    _current(line, seen)
    message = c.text(message, "message", e.MAX_MESSAGE, lines=True)
    whole = repositories.revision_at(repo, merged) if merged else None
    s, before = store(), _tree(line.head_id)
    written = {x["id"]: x["content"] for x in items if isinstance(x["content"], dict)}
    after = before.arranged([(x["id"], UNSAVED if x["id"] in written else x["content"], x["parent"]) for x in items])
    draft = _Draft(ctx, repo, kind, after)
    draft.given = "items"
    here = before.entries
    owners = s.contents.owners([x.content for i, x in after.entries.items()
                                if i not in written and (i not in here or here[i].content != x.content)])
    draft._know([i for i in after.entries if i not in here])
    for x in items:
        if x.get("type") and x["id"] not in here and x["id"] not in draft.known:
            draft.added[x["id"]] = e.Item(id=x["id"], repository_id=repo.id, type=x["type"])
            draft.known[x["id"]] = x["type"]
    for i, x in after.entries.items():
        if (i not in here and i not in draft.known) or owners.get(x.content, i) != i or (
                i not in written and x.content not in owners and (i not in here or here[i].content != x.content)):
            raise Rejected("items", "unknown")
    draft.writing = {i: _Writing(x["title"], x["body"], dict(x["fields"]), i) for i, x in written.items()}
    draft.placed = {i: i for i, x in after.entries.items() if i not in here or here[i].parent != x.parent}
    contents = draft.finish()
    s.items.add(list(draft.added.values()))
    s.contents.add(contents)
    return write(ctx, repo, line, before, draft.tree, how=how, message=message, merged=whole and whole.id)


def _tree(revision_id: UUID | None) -> Tree:
    return Tree(store().revisions.entries(revision_id) if revision_id else {})


def _current(line: e.Branch, seen: Any) -> None:
    if seen is not ANY and str(seen or "") != str(line.head_id or ""):
        raise Refused("versions_out_of_date")


def restore(ctx: Context, repository_id: Any, revision_id: Any, *, branch: Any = None, seen: Any = ANY,
            message: str = "", manager: bool = False) -> e.Revision:
    """Make an earlier revision's tree the branch's newest. What came between stays in the history."""
    repo, _ = repositories.opened(ctx, repository_id)
    line = repositories.writable(repo, branch, manager)
    _current(line, seen)
    message = c.text(message, "message", e.MAX_MESSAGE, lines=True)
    then = repositories.revision_at(repo, revision_id)
    if then is None:
        raise Refused("no_such_revision")
    return write(ctx, repo, line, _tree(line.head_id), _tree(then.id), how=e.RESTORE, message=message)


def write(ctx: Context, repo: e.Repository, line: e.Branch, before: Tree, after: Tree, *, how: str, message: str,
          merged: UUID | None = None) -> e.Revision:
    """Keep ``after`` as the branch's next revision. The caller holds the repository."""
    s, at = store(), now()
    changed = compare(before, after)
    if not changed and not merged:
        raise Refused("versions_nothing_changed")
    repo.revisions += 1
    made = e.Revision(
        id=new_id(), repository_id=repo.id, branch_id=line.id, number=repo.revisions, how=how,
        parent_id=line.head_id, merged_id=merged, message=message, hash=after.hash(), items=len(after),
        changed={str(i): {"how": what, "content": str((after if i in after else before).entries[i].content)}
                 for i, what in changed.items()},
        created_by=ctx.actor.id, created_at=at)
    s.revisions.add(made, after.entries)
    line.head_id = made.id
    line.updated_at = repo.updated_at = at
    s.branches.save(line)
    s.repositories.save(repo)
    ctx.emit(RevisionSaved(revision=made.id, repository=repo.id, container=repo.container_id, kind=repo.kind,
                           branch=line.id, main=line.id == repo.main_id, number=made.number, how=how,
                           person=ctx.actor.id))
    return made
