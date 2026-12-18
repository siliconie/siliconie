"""Authority's ports: the storage contract, and small helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, ContainerRef, Contract, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Blocked, Rejected
from ..domain.repositories import Assignments, Crossings, EntitlementStore, Links, Relationships, Roles


@contract
class Store(Contract):
    """Where authority keeps its records."""

    name = "authority.store"
    mode = Mode.ONE

    roles: Roles
    assignments: Assignments
    relationships: Relationships
    links: Links
    entitlements: EntitlementStore
    crossings: Crossings


def store() -> Store:
    return registry.one("authority.store")


def now() -> datetime:
    return datetime.now(timezone.utc)


def ref(container_id: UUID) -> ContainerRef:
    found = registry.one("kernel.container_directory").resolve(container_id)
    if found is None:
        raise NotFound(code="container_not_found")
    return found


def platform_root() -> UUID | None:
    """The platform's own root container: the first root made. Workspaces may be roots of their own trees, but
    platform permissions are used only here, and platform staff roles are held here."""
    found = _cache().get(PLATFORM_KEY)
    if found is None:
        from siliconie.container.interface import api as containers

        root = containers.root()
        if root is None:
            return None
        found = root.id
        _cache().set(PLATFORM_KEY, found, 3600)
    return found


def at_platform(where: ContainerRef) -> bool:
    return where.id == platform_root()


VERSION_KEY = "authority:version"
PLATFORM_KEY = "authority:platform-root"


def _cache() -> Any:
    return registry.one("kernel.cache")


def version() -> int:
    return _cache().get(VERSION_KEY) or 0


def changed() -> None:
    """Make every kept answer about access stale. The store calls this on each write, and again on commit."""
    _cache().incr(VERSION_KEY)


@contextmanager
def refusals() -> Iterator[None]:
    """Turn the domain's refusals into the kernel's errors."""
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields={exc.field: exc.code}) from None
    except Blocked as exc:
        raise Conflict(exc.message or None, code=exc.code) from None
