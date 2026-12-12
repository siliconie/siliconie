"""Entitlements (D12): which features a container may use. Checked only where the setting
``authority.entitlements.enforced`` is on; the root and the core packages are always entitled."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from siliconie.kernel import ContainerRef, Context
from siliconie.kernel.settings import resolve

from siliconie.container.interface import api as containers

from ..domain import rules
from ..domain.entities import Entitlements
from .ports import at_platform, now, refusals, store

CORE = ("kernel", "identity", "container", "authority")


def keys(where: ContainerRef) -> set[str]:
    """The keys held here and above."""
    return {k for e in store().entitlements.many(where.path) for k in e.keys}


def own(container_id: UUID) -> list[str]:
    found = store().entitlements.get(container_id)
    return [] if found is None else list(found.keys)


def put(ctx: Context | None, container_id: UUID, wanted: Iterable[str]) -> list[str]:
    with refusals():
        clean = rules.check_keys(wanted)
    store().entitlements.put(Entitlements(container_id=container_id, keys=clean, changed_at=now()))
    if ctx is not None:
        ctx.changed("keys", resource=container_id)
    return clean


def inside(container_id: UUID) -> list[dict[str, Any]]:
    """The places inside this one that hold licences of their own, as templates give each part its own."""
    below = {c.id: c for c in containers.descendants(container_id)}
    return [{"container": e.container_id, "name": below[e.container_id].name, "keys": list(e.keys)}
            for e in store().entitlements.many(list(below)) if e.keys]


def revoke(ctx: Context, container_id: UUID, unwanted: Iterable[str]) -> list[UUID]:
    """Take packages back from a place and from every place inside it; returns the places that lost any."""
    with refusals():
        gone = set(rules.check_keys(unwanted))
    ids = [container_id, *(c.id for c in containers.descendants(container_id))]
    changed = []
    for e in store().entitlements.many(ids):
        kept = [k for k in e.keys if k not in gone]
        if len(kept) != len(e.keys):
            store().entitlements.put(Entitlements(container_id=e.container_id, keys=kept, changed_at=now()))
            ctx.changed("keys", resource=e.container_id)
            changed.append(e.container_id)
    return changed


def entitled(ctx: Any, operation: str) -> bool | None:
    return holds(ctx.container, operation)


def holds(where: ContainerRef, operation: str) -> bool | None:
    """Whether a place may use an operation or a whole package; None where licences are not enforced."""
    if not resolve("authority.entitlements.enforced", where):
        return None
    if at_platform(where) or operation.split(".")[0] in CORE:
        return True
    return rules.entitled(keys(where), operation)
