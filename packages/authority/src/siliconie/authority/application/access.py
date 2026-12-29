"""Who may do what, where: the decision authority gives the kernel (design D6, D7, D8).

For an actor in a container, the roles that count are those
  - held in this container or above it, up to the nearest isolation boundary, or
  - held at the root by a role that crosses boundaries (platform staff), while they have access open to the place
    (``authority.crossing.open``, with a reason and for a short time); such decisions are marked as crossings and
    audited, reads included,
and only while the assignment is in its window and the actor is an active member where it is held. At the root
itself a crossing role grants only the permissions it names, never its wildcard.

The answer is worked out once per actor and container and kept in the kernel cache until anything it depends on
changes (D14)."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from dataclasses import replace as _replace
from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import ContainerRef, Decision, registry
from siliconie.kernel.relations import relations
from siliconie.kernel.settings import resolve

from siliconie.container.interface import api as containers

from ..domain.entities import (CONTAINER_WIDE, EVERYONE_ROLE, EVERYTHING, MEMBER_BASICS, MEMBERS, NONE, OWNER, PERSON,
                               ROLE, Link, Relationship, Role)
from ..domain.rules import MAX_DEPTH
from .catalogue import catalogue
from .ports import at_platform, platform_root, ref, store, version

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
    windows = None
    for a in current:
        role = roles.get(a.role_id)
        if role is None or role.retired:
            continue
        if a.container_id in reach:
            # staff roles act at the root by what they name; their reach into places needs an open window
            inside.append(_replace(role, wildcard=NONE) if role.crosses_boundaries and a.container_id == platform
                          else role)
        elif a.container_id == platform and role.crosses_boundaries:
            if windows is None:
                windows = (store().crossings.open_for(actor_id, where.boundary, now)
                           if crossing_required() else None)
                if windows is not None:
                    edges.extend(w.until for w in windows)
            if windows is None or windows:
                crossing.append(role)
    inside.extend(store().roles.by_code(EVERYONE_ROLE, ()))
    return Access(_held(inside), _held(crossing), member=bool(member_of & set(reach)),
                  until=min(edges) if edges else None)


def crossing_required() -> bool:
    """Whether platform staff need an open window to act inside places: a platform setting, on by default."""
    platform = platform_root()
    return platform is None or resolve("authority.crossing.required", ref(platform)) is not False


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


def open_here(where: ContainerRef) -> frozenset[str]:
    """What every active member may use here without a role: the basics, and what the place opened to them."""
    return MEMBER_BASICS | set(resolve("authority.open", where) or [])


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
    if ctx.actor.is_a("service"):
        # Authority keeps people's roles. A service account is allowed by the package that lets it in, such as the
        # gateway for its client systems; where none does, the answer is still no.
        return None
    found = access(ctx.actor.id, where, ctx.now)
    if found.member and not root_only and permission in open_here(where):
        return Decision(True, "open to members", by="open")
    if found.inside.covers(permission, root_only=root_only):
        return Decision(True, "role", by="role:" + ",".join(found.inside.roles))
    if found.crossing.covers(permission, root_only=root_only):
        return Decision(True, "crossing", by="crossing:" + ",".join(found.crossing.roles), audit=True, tell=True)
    if resource is not None and resource.id is not None and related(ctx, permission, resource):
        return Decision(True, "relationship", by="relationship")
    if not found.member and not found.crossing.roles:
        return Decision(False, "not a member here", code="not_member")
    return Decision(False, "no role grants it", code="no_role")


def _reach(where: ContainerRef) -> list[UUID]:
    path = list(where.path)
    return path[path.index(where.boundary):]


class _Holder:
    """One actor's relations to records, worked out once per decision."""

    def __init__(self, actor_id: UUID, reach: list[UUID], now: datetime) -> None:
        self.actor, self.reach, self.now = actor_id, set(reach), now
        self._roles: dict[UUID, set[str]] = {}
        self._member: dict[UUID, bool] = {}

    def roles_at(self, container_id: UUID) -> set[str]:
        if container_id not in self._roles:
            self._roles[container_id] = set(access(self.actor, ref(container_id), self.now).inside.roles)
        return self._roles[container_id]

    def member_of(self, container_id: UUID) -> bool:
        if container_id not in self._member:
            self._member[container_id] = containers.is_member(self.actor, container_id)
        return self._member[container_id]

    def holds(self, link: Link) -> bool:
        if link.subject_kind == PERSON:
            return link.subject_id == str(self.actor)
        if link.subject_kind == ROLE:
            return link.subject_id in self.roles_at(link.container_id)
        if link.subject_kind == MEMBERS:
            return self.member_of(UUID(link.subject_id))
        return False

    def relations(self, record: Relationship, depth: int = 0) -> set[str]:
        """What the actor holds on a record: owning it, its links, and what comes down from above."""
        if record.container_id not in self.reach:
            return set()
        held = record.relations_of(self.actor)
        held |= {link.relation for link in store().links.of_record(record.id) if self.holds(link)}
        if record.parent and depth < MAX_DEPTH and relations.inherits(record.resource):
            above = store().relationships.get(*record.parent)
            if above is not None:
                from_above = self.relations(above, depth + 1)
                held |= {n for n in relations.of(record.resource)
                         if relations.from_parent(record.resource, n) & from_above}
        return held


def related(ctx: Any, permission: str, resource: Any) -> bool:
    names = {name for res, name in relations.granting(permission) if res == resource.type}
    if not names:
        return False
    found = store().relationships.get(resource.type, str(resource.id))
    if found is None:
        return False
    return bool(_Holder(ctx.actor.id, _reach(ctx.container), ctx.now).relations(found) & names)


def relations_of(ctx: Any, record: Relationship) -> set[str]:
    """The relations the caller holds on a record."""
    return _Holder(ctx.actor.id, _reach(ctx.container), ctx.now).relations(record)


def related_ids(ctx: Any, permission: str, limit: int = 10000) -> dict[str, list[str]]:
    """For a list: the ids of each resource's records the actor's relations grant ``permission`` on, counting
    relations that come down from records above."""
    wanted: dict[str, set[str]] = {}
    for res, name in relations.granting(permission):
        wanted.setdefault(res, set()).add(name)
    if not wanted:
        return {}
    reach = _reach(ctx.container)
    holder = _Holder(ctx.actor.id, reach, ctx.now)
    member_of = [m.container for m in containers.memberships_of(ctx.actor.id) if m.container in holder.reach]
    s = store()
    held: dict[UUID, set[str]] = {}
    records: dict[UUID, Relationship] = {}
    for r in s.relationships.owned(ctx.actor.id, reach, limit):
        records[r.id] = r
        held.setdefault(r.id, set()).add(OWNER)
    links = s.links.held(ctx.actor.id, {c: holder.roles_at(c) for c in reach}, member_of, reach, limit)
    for r in s.relationships.many({link.record_id for link in links} - set(records)):
        records[r.id] = r
    for link in links:
        held.setdefault(link.record_id, set()).add(link.relation)
    frontier = list(records.values())
    for _ in range(MAX_DEPTH):
        if not frontier:
            break
        by_key = {(r.resource, r.resource_id): r for r in frontier}
        frontier = []
        for child in s.relationships.children(by_key, reach, limit):
            if not relations.inherits(child.resource):
                continue
            above = held.get(by_key[child.parent].id, set())
            gained = {n for n in relations.of(child.resource) if relations.from_parent(child.resource, n) & above}
            gained -= held.get(child.id, set())
            if gained:
                records[child.id] = child
                held.setdefault(child.id, set()).update(gained)
                frontier.append(child)
    out: dict[str, list[str]] = {res: [] for res in wanted}
    for record_id, names in held.items():
        r = records[record_id]
        if r.resource in wanted and names & wanted[r.resource]:
            out[r.resource].append(r.resource_id)
    return {res: sorted(ids)[:limit] for res, ids in out.items()}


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
