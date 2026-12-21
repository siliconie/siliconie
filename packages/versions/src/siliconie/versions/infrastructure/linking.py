"""Repositories and their items as things links may join, where links is installed. Those whose own package manages
them are left out: that package decides who may see them, and can plug them in itself.

Seeing one takes ``versions.read`` in its place, linking from it ``versions.write`` while it is not archived. An item
is part of its repository, so when the repository goes, the links of its items go with it."""
from __future__ import annotations

import dataclasses
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, allowed, on, plugin, registry

from siliconie.links.interface import api as links
from siliconie.links.interface.ends import End

from ..application import repositories
from ..application.ports import kind_of, store
from ..domain import entities as e
from ..domain.tree import Tree

READ, WRITE = "versions.read", "versions.write"


def _uuid(value: Any) -> UUID | None:
    try:
        return value if isinstance(value, UUID) else UUID(str(value))
    except ValueError:
        return None


def _general(repo: e.Repository | None) -> e.Repository | None:
    kind = kind_of(repo.kind) if repo is not None else None
    return repo if kind is not None and not kind.managed else None


def _repository(repository_id: Any) -> e.Repository | None:
    key = _uuid(repository_id)
    return _general(store().repositories.get(key)) if key is not None else None


def _may(ctx: Any, repo: e.Repository, permission: str) -> bool:
    if ctx.actor.system:
        return True
    there = registry.one("kernel.container_directory").resolve(repo.container_id)
    return there is not None and allowed(dataclasses.replace(ctx, container=there), permission)


def _titles(repo: e.Repository, items: list[UUID]) -> dict[UUID, str]:
    """What the items are called on the main branch now; those it no longer has are left out."""
    head = repositories.revision_at(repo)
    if head is None:
        return {}
    tree = Tree(store().revisions.entries(head.id))
    there = {i: tree.entries[i].content for i in items if i in tree}
    titles = store().contents.titles(list(there.values()))
    return {i: titles.get(c, "") for i, c in there.items()}


@plugin("versions_repositories", default=True)
class Repositories(End):
    type = e.REPOSITORY

    def place(self, ctx: Any, thing_id: str) -> UUID | None:
        found = _repository(thing_id)
        return found.container_id if found else None

    def can_see(self, ctx: Any, thing_id: str) -> bool:
        found = _repository(thing_id)
        return found is not None and _may(ctx, found, READ)

    def can_link(self, ctx: Any, thing_id: str) -> bool:
        found = _repository(thing_id)
        return found is not None and found.status == e.ACTIVE and _may(ctx, found, WRITE)

    def about(self, ctx: Any, thing_ids: list[str]) -> dict[str, dict[str, Any]]:
        out = {}
        for i in thing_ids:
            found = _repository(i)
            if found is not None:
                out[i] = {"title": found.title, "link": f"/repositories/{found.id}"}
        return out


@plugin("versions_items", default=True)
class Items(End):
    type = e.ITEM

    def _home(self, thing_id: str) -> e.Repository | None:
        key = _uuid(thing_id)
        if key is None:
            return None
        return _repository(store().items.repositories_of([key]).get(key))

    def place(self, ctx: Any, thing_id: str) -> UUID | None:
        found = self._home(thing_id)
        return found.container_id if found else None

    def within(self, ctx: Any, thing_id: str) -> str:
        found = self._home(thing_id)
        return str(found.id) if found else ""

    def can_see(self, ctx: Any, thing_id: str) -> bool:
        found = self._home(thing_id)
        return found is not None and _may(ctx, found, READ)

    def visible(self, ctx: Any, thing_ids: list[str]) -> set[str]:
        keys = {i: _uuid(i) for i in thing_ids}
        homes = store().items.repositories_of([k for k in keys.values() if k is not None])
        seen: dict[UUID, bool] = {}
        out = set()
        for i, key in keys.items():
            repo_id = homes.get(key) if key is not None else None
            if repo_id is None:
                continue
            if repo_id not in seen:
                repo = _repository(repo_id)
                seen[repo_id] = repo is not None and _may(ctx, repo, READ)
            if seen[repo_id]:
                out.add(i)
        return out

    def can_link(self, ctx: Any, thing_id: str) -> bool:
        found = self._home(thing_id)
        return found is not None and found.status == e.ACTIVE and _may(ctx, found, WRITE)

    def about(self, ctx: Any, thing_ids: list[str]) -> dict[str, dict[str, Any]]:
        keys = {i: _uuid(i) for i in thing_ids}
        homes = store().items.repositories_of([k for k in keys.values() if k is not None])
        by_repo: dict[UUID, list[UUID]] = {}
        for key, repo_id in homes.items():
            by_repo.setdefault(repo_id, []).append(key)
        named: dict[UUID, dict[str, Any]] = {}
        for repo_id, items in by_repo.items():
            repo = _repository(repo_id)
            if repo is None:
                continue
            for item, title in _titles(repo, items).items():
                named[item] = {"title": title, "within": repo.title,
                               "link": f"/repositories/{repo.id}/items/{item}"}
        return {i: named[k] for i, k in keys.items() if k in named}


@on("versions.repository.removed")
def removed(ctx: Context, event: Any) -> None:
    links.forget(ctx, e.REPOSITORY, str(event.repository))
    links.forget_within(ctx, e.ITEM, str(event.repository))


PLUGINS = [Repositories, Items]
LISTENERS = [removed]
