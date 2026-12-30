"""The kernel's container directory, answered from container's own records.

Every request asks for its container, so answers are kept in the kernel cache. Any change to the tree (a status,
a move, a new container) bumps one version number, which makes every kept answer stale at once: a move or a
suspension reaches the whole subtree without walking it."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import ContainerRef, plugin, registry
from siliconie.kernel.contracts import ContainerDirectory

from ..domain.entities import ACTIVE
from .ports import store

VERSION_KEY = "container:tree-version"
KEEP = 300  # seconds


def _cache():
    return registry.one("kernel.cache")


def changed() -> None:
    """Make every kept answer stale. The store calls this on every write to a container or a kind, and again
    when the transaction commits, so an answer read in between is not kept."""
    _cache().incr(VERSION_KEY)


def ref_of(path: list[UUID]) -> ContainerRef | None:
    """The kernel's view of the container at the end of ``path``. Inactive when it or any container above it is
    not active."""
    s = store()
    rows = {c.id: c for c in s.containers.many(path)}
    if len(rows) != len(path):
        return None
    kinds = s.kinds.all()
    boundary = path[0]
    for cid in path:
        k = kinds.get(rows[cid].kind)
        if k is not None and k.isolates:
            boundary = cid
    own = rows[path[-1]]
    return ContainerRef(id=own.id, kind=own.kind, path=tuple(path), boundary=boundary,
                        active=all(rows[cid].status == ACTIVE for cid in path))


@plugin("stored", default=True)
class StoredDirectory(ContainerDirectory):
    """Containers as the container package keeps them."""

    def resolve(self, container_id: UUID) -> ContainerRef | None:
        version = _cache().get(VERSION_KEY) or 0
        key = f"container:{container_id}:ref:{version}"
        found = _cache().get(key)
        if found is not None:
            return found
        own = store().containers.get(container_id)
        if own is None:
            return None
        found = ref_of(list(own.path))
        if found is not None:
            _cache().set(key, found, KEEP)
        return found

    def platform(self) -> ContainerRef | None:
        roots = store().containers.roots()  # the top-level place of kind "platform", else the first one made
        return self.resolve(roots[0].id) if roots else None
