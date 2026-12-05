"""Entitlements (D12): which features a container may use. Checked only where the setting
``authority.entitlements.enforced`` is on; the root and the core packages are always entitled."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from siliconie.kernel import ContainerRef, Context
from siliconie.kernel.settings import resolve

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


def entitled(ctx: Any, operation: str) -> bool | None:
    where = ctx.container
    if not resolve("authority.entitlements.enforced", where):
        return None
    if at_platform(where) or operation.split(".")[0] in CORE:
        return True
    return rules.entitled(keys(where), operation)
