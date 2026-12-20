"""Reading trees, items and history, comparing, and naming editions."""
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
from .events import EditionNamed
from .ports import as_uuid, files, now, store


@dataclass
class At:
    """A repository's tree at one revision; an empty tree, without a revision, where nothing was saved."""

    repository: e.Repository
    revision: e.Revision | None
    tree: Tree


def at(ctx: Context, repository_id: Any, where: Any = None) -> At:
    repo = repositories.get(ctx, repository_id)
    found = repositories.revision_at(repo, where)
    return At(repo, found, Tree(store().revisions.entries(found.id) if found else {}))


def items(shown: At, ids: list[Any]) -> list[tuple[UUID, e.Content]]:
    """What some items say, in the order asked."""
    wanted = [as_uuid(i, "no_such_version_item") for i in ids]
    if any(i not in shown.tree for i in wanted):
        raise Refused("no_such_version_item")
    contents = store().contents.many([shown.tree.entries[i].content for i in wanted])
    return [(i, contents[shown.tree.entries[i].content]) for i in wanted]


def contents(ctx: Context, repository_id: Any, ids: list[UUID]) -> list[e.Content]:
    repo = repositories.get(ctx, repository_id)
    found = store().contents.many(ids)
    if any(i not in found or found[i].repository_id != repo.id for i in ids):
        raise Refused("no_such_content")
    return list(found.values())


def graph(ctx: Context, repository_id: Any, upto: int, limit: int) -> list[tuple[UUID, int, UUID | None, UUID | None]]:
    return store().revisions.graph(repositories.get(ctx, repository_id).id, upto, limit)


def _reach(start: e.Revision) -> list[tuple[UUID, int]]:
    """Where a revision's history lies: on its branch up to its number, then on the branch that one started from, up
    to where it did, and so on."""
    s = store()
    out = [(start.branch_id, start.number)]
    line = s.branches.get(start.branch_id)
    while line is not None and line.base_id:
        base = s.revisions.get(line.base_id)
        if base is None:
            break
        out.append((base.branch_id, base.number))
        line = s.branches.get(base.branch_id)
    return out


def history(ctx: Context, repository_id: Any, where: Any, item: UUID | None, after: str | None, limit: int
            ) -> list[e.Revision]:
    """A branch's or a revision's history, newest first; of one item, the revisions that changed it."""
    repo = repositories.get(ctx, repository_id)
    start = repositories.revision_at(repo, where)
    if start is None:
        return []
    last = store().revisions.get(UUID(after)) if after else None
    return store().revisions.history(repo.id, _reach(start), item, last.number if last else None, limit)


def compared(ctx: Context, repository_id: Any, old: Any, new: Any) -> tuple[At, At, dict[UUID, list[str]]]:
    a, b = at(ctx, repository_id, old), at(ctx, repository_id, new)
    return a, b, compare(a.tree, b.tree)


def item_compared(ctx: Context, repository_id: Any, item: Any, old: Any, new: Any) -> dict[str, Any]:
    """What one item said in two revisions, and how its body changed."""
    a, b = at(ctx, repository_id, old).tree, at(ctx, repository_id, new).tree
    key = as_uuid(item, "no_such_version_item")
    if key not in a and key not in b:
        raise Refused("no_such_version_item")
    contents = store().contents.many([t.entries[key].content for t in (a, b) if key in t])
    was = contents[a.entries[key].content] if key in a else None
    now_ = contents[b.entries[key].content] if key in b else None
    before, after = was.fields if was else {}, now_.fields if now_ else {}
    return {"item": key, "old": was, "new": now_, "body": c.lines(was.body if was else "", now_.body if now_ else ""),
            "fields": sorted(k for k in {*before, *after} if before.get(k) != after.get(k))}


# -- editions -------------------------------------------------------------------------------------------------------
def editions(ctx: Context, repository_id: Any, after: str | None, limit: int) -> list[e.Edition]:
    return store().editions.page(repositories.get(ctx, repository_id).id, after, limit)


def name_edition(ctx: Context, repository_id: Any, name: str, where: Any = None, note: str = "") -> e.Edition:
    repo, _ = repositories.opened(ctx, repository_id)
    name = c.text(name, "name", e.MAX_NAME, required=True)
    if store().editions.named(repo.id, name) is not None:
        raise Rejected("name", "taken")
    found = repositories.revision_at(repo, where)
    if found is None:
        raise Refused("versions_nothing_saved")
    made = e.Edition(id=new_id(), repository_id=repo.id, revision_id=found.id, name=name,
                     note=c.text(note, "note", 4000, lines=True), created_by=ctx.actor.id, created_at=now())
    store().editions.add(made)
    ctx.emit(EditionNamed(edition=made.id, revision=found.id, repository=repo.id, container=repo.container_id,
                          kind=repo.kind, name=name))
    return made


def remove_edition(ctx: Context, repository_id: Any, edition_id: Any) -> None:
    """Take the name away. The revision stays."""
    repo, _ = repositories.opened(ctx, repository_id)
    found = store().editions.get(as_uuid(edition_id, "no_such_edition"))
    if found is None or found.repository_id != repo.id:
        raise Refused("no_such_edition")
    store().editions.remove(found.id)


def file_link(ctx: Context, repository_id: Any, content_id: UUID, file_id: UUID) -> dict[str, Any]:
    """A link to a file, through a content that names it."""
    repo = repositories.get(ctx, repository_id)
    found = store().contents.get(content_id)
    if found is None or found.repository_id != repo.id or str(file_id) not in found.files:
        raise Refused("no_such_version_file")
    return files().link(ctx, str(file_id))
