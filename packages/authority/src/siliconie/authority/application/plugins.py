"""Authority's plug-ins into the kernel and container contracts."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Decision, ResourceRef, plugin
from siliconie.kernel.contracts import Authorizer, Entitlements

from siliconie.container.interface.api import MemberGuard

from . import access, assignments, entitlements


@plugin("roles", default=True)
class RoleAuthorizer(Authorizer):
    """Roles, membership and relationships (D6)."""

    def decide(self, ctx: Any, permission: str, resource: ResourceRef | None) -> Decision | None:
        return access.decide(ctx, permission, resource)

    def filter(self, ctx: Any, permission: str, rows: Any) -> Any:
        """A list shows everything when a role grants the permission, and otherwise only the records the
        actor's relationships grant it on."""
        decision = access.decide(ctx, permission, None)
        if decision is None or decision.allowed:
            return rows
        if decision.code == "platform_only" or ctx.actor.anonymous:
            return rows.none()
        found = access.related_ids(ctx, permission)
        ids = [i for values in found.values() for i in values]
        return rows.filter(pk__in=ids) if ids else rows.none()


@plugin("stored", default=True)
class StoredEntitlements(Entitlements):
    """The entitlement keys authority keeps per container (D12)."""

    def entitled(self, ctx: Any, operation: str) -> bool | None:
        return entitlements.entitled(ctx, operation)


@plugin("last_owner", default=True)
class LastOwnerGuard(MemberGuard):
    """A container keeps at least one owner (D9)."""

    def check(self, ctx: Any, container_id: UUID, member_id: UUID, action: str) -> None:
        assignments.guard_member(ctx, container_id, member_id)
