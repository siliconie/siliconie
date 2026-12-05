"""Who may do what, where: the decision authority gives the kernel (design D6, D7, D8).

For an actor in a container, the roles that count are those
  - held in this container or above it, up to the nearest isolation boundary, or
  - held at the root by a role that crosses boundaries (platform staff); such decisions are marked as crossings,
and only while the assignment is in its window and the actor is an active member where it is held.

The answer is worked out once per actor and container and kept in the kernel cache until anything it depends on
changes (D14)."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import ContainerRef, Decision, registry
from siliconie.kernel.relations import relations
from siliconie.kernel.settings import resolve

from siliconie.container.interface import api as containers

from ..domain.entities import CONTAINER_WIDE, EVERYONE_ROLE, EVERYTHING, NONE, Role
from .catalogue import catalogue
from .ports import at_platform, platform_root, store, version

KEEP = 300  # seconds
_STRENGTH = {NONE: 0, CONTAINER_WIDE: 1, EVERYTHING: 2}


@dataclass(frozen=True)
class Held:
    """What a set of roles grants."""

    permissions: frozenset[str] = frozenset()
    wildcard: str = NONE
    roles: tuple[str, ...] = ()

    def covers(self, permission: str, *, root_only: bool) -> bool:
        if self.wildcard == EVERYTHING or (self.wildcard == CONTAINER_WIDE and not root_only):
            return True
        return permission in self.permissions


@dataclass(frozen=True)
class Access:
    inside: Held = field(default_factory=Held)
    crossing: Held = field(default_factory=Held)
    member: bool = False  # an active member here, or above within reach
    until: datetime | None = None  # the earliest moment an assignment window opens or closes


def _held(roles: list[Role]) -> Held:
    perms: set[str] = set()
    wildcard = NONE
    roles = [r for r in roles if not r.retired]
    for r in roles:
        perms |= r.grants()
        if _STRENGTH[r.wildcard] > _STRENGTH[wildcard]:
            wildcard = r.wildcard
    return Held(frozenset(perms), wildcard, tuple(sorted({r.code for r in roles})))


def compute(actor_id: UUID, where: ContainerRef, now: datetime) -> Access:
    path = list(where.path)
    reach = path[path.index(where.boundary):]
    platform = platform_root()
    looked = set(path) | ({platform} if platform else set())
    member_of = {m.container for m in containers.memberships_of(actor_id)} & looked
    held = [a for a in store().assignments.held(actor_id, looked) if a.container_id in member_of]
    edges = [t for a in held for t in (a.effective_from, a.effective_until) if t is not None and t > now]
    current = [a for a in held if a.is_effective(now)]
    roles = store().roles.many({a.role_id for a in current})
    inside, crossing = [], []
    for a in current:
        role = roles.get(a.role_id)
        if role is None or role.retired:
            continue
        if a.container_id in reach:
            inside.append(role)
        elif a.container_id == platform and role.crosses_boundaries:
            crossing.append(role)
    inside.extend(store().roles.by_code(EVERYONE_ROLE, ()))
    return Access(_held(inside), _held(crossing), member=bool(member_of & set(reach)),
                  until=min(edges) if edges else None)


def access(actor_id: UUID, where: ContainerRef, now: datetime) -> Access:
    cache = registry.one("kernel.cache")
    shape = hashlib.blake2b(f"{where.path}|{where.boundary}".encode(), digest_size=8).hexdigest()
    key = f"authority:access:{actor_id}:{where.id}:{shape}:{version()}"
    found = cache.get(key)
    if found is not None and (found.until is None or now < found.until):
        return found
    found = compute(actor_id, where, now)
    cache.set(key, found, KEEP)
    return found


def open_here(where: ContainerRef) -> set[str]:
    return set(resolve("authority.open", where) or [])


# The decision ------------------------------------------------------------------------------------------------------

ALLOW_SYSTEM = Decision(True, "system", by="system")


def decide(ctx: Any, permission: str, resource: Any = None) -> Decision | None:
    cat = catalogue()
    if permission not in cat.permissions:
        return None  # D2: not ours to judge
    if ctx.actor.system:
        return ALLOW_SYSTEM
    if permission in cat.public:
        return Decision(True, "public", by="public")
    where = ctx.container
    root_only = permission in cat.root_only
    if root_only and not at_platform(where):
        return Decision(False, "platform permission outside the root", code="platform_only")
    if ctx.actor.anonymous:
        return Decision(False, "not signed in", code="no_role")
    found = access(ctx.actor.id, where, ctx.now)
    if found.member and not root_only and permission in open_here(where):
        return Decision(True, "open to members", by="open")
    if found.inside.covers(permission, root_only=root_only):
        return Decision(True, "role", by="role:" + ",".join(found.inside.roles))
    if found.crossing.covers(permission, root_only=root_only):
        return Decision(True, "crossing", by="crossing:" + ",".join(found.crossing.roles))
    if resource is not None and resource.id is not None and related(ctx, permission, resource):
        return Decision(True, "relationship", by="relationship")
    if not found.member and not found.crossing.roles:
        return Decision(False, "not a member here", code="not_member")
    return Decision(False, "no role grants it", code="no_role")


def related(ctx: Any, permission: str, resource: Any) -> bool:
    names = {name for res, name in relations.granting(permission) if res == resource.type}
    if not names:
        return False
    found = store().relationships.get(resource.type, str(resource.id))
    if found is None:
        return False
    path = list(ctx.container.path)
    if found.container_id not in path[path.index(ctx.container.boundary):]:
        return False
    return bool(found.relations_of(ctx.actor.id) & names)


def related_ids(ctx: Any, permission: str, limit: int = 10000) -> dict[str, list[str]]:
    """For a list: the ids of each resource's records the actor's relationships grant ``permission`` on."""
    path = list(ctx.container.path)
    reach = path[path.index(ctx.container.boundary):]
    by_resource: dict[str, set[str]] = {}
    for res, name in relations.granting(permission):
        by_resource.setdefault(res, set()).add(name)
    return {res: store().relationships.related_ids(ctx.actor.id, res, names, reach, limit)
            for res, names in by_resource.items()}


def explain(ctx: Any, actor_id: UUID, where: ContainerRef, permission: str) -> dict[str, Any]:
    """Why an actor may or may not use a permission here: for platform staff (authority.access.explain)."""
    cat = catalogue()
    found = compute(actor_id, where, ctx.now)
    root_only = permission in cat.root_only
    if permission not in cat.permissions:
        step, allowed = "unknown_permission", None
    elif permission in cat.public:
        step, allowed = "public", True
    elif root_only and not at_platform(where):
        step, allowed = "platform_only", False
    elif found.member and not root_only and permission in open_here(where):
        step, allowed = "open", True
    elif found.inside.covers(permission, root_only=root_only):
        step, allowed = "role", True
    elif found.crossing.covers(permission, root_only=root_only):
        step, allowed = "crossing", True
    elif not found.member and not found.crossing.roles:
        step, allowed = "not_member", False
    else:
        step, allowed = "no_role", False
    return {"permission": permission, "allowed": allowed, "step": step, "member": found.member,
            "roles": list(found.inside.roles), "crossing_roles": list(found.crossing.roles),
            "root_only": root_only, "relations": [f"{r}:{n}" for r, n in relations.granting(permission)]}


def permissions_here(actor_id: UUID, where: ContainerRef, now: datetime) -> dict[str, Any]:
    """Everything the actor may use here, spelled out (wildcards expanded)."""
    cat = catalogue()
    found = access(actor_id, where, now)
    out = set()
    for p in cat.permissions:
        root_only = p in cat.root_only
        if root_only and not at_platform(where):
            continue
        if (p in cat.public or found.inside.covers(p, root_only=root_only)
                or found.crossing.covers(p, root_only=root_only)
                or (found.member and not root_only and p in open_here(where))):
            out.add(p)
    return {"permissions": sorted(out), "roles": list(found.inside.roles), "crossing_roles": list(found.crossing.roles),
            "member": found.member}
