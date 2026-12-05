"""Authority's records: roles, assignments of roles to people in containers, relationships to records, and a
container's entitlements. Plain dataclasses; the standard library only."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

# How much a role covers beyond its listed permissions.
NONE = ""  # only the permissions listed
CONTAINER_WIDE = "*"  # every permission that is not for the root alone
EVERYTHING = "**"  # every permission, the root's included; only at the root
WILDCARDS = (NONE, CONTAINER_WIDE, EVERYTHING)

# Assignment statuses.
ACTIVE, SUSPENDED, REVOKED, EXPIRED = "active", "suspended", "revoked", "expired"
ENDED = (REVOKED, EXPIRED)

# Relationship statuses: a person owns the record; the container holds it; nobody does, until it is claimed.
OWNED, HELD, ORPHANED = "owned", "container", "orphaned"
OWNER, COLLABORATOR = "owner", "collaborator"

# What happens to a departing member's records (the setting authority.ownership.on_leave).
ON_LEAVE = (HELD, ORPHANED, "keep")

OWNER_ROLE = "owner"
EVERYONE_ROLE = "everyone"  # held by every signed-in actor, everywhere; packages suggest what it grants


@dataclass
class Role:
    id: UUID
    code: str
    label: str
    audience: str
    container_id: UUID | None = None  # None: a platform role, offered in every container
    permissions: list[str] = field(default_factory=list)  # as packages suggest them (platform) or as written (custom)
    added_permissions: list[str] = field(default_factory=list)  # platform roles: what platform admins added
    wildcard: str = NONE
    crosses_boundaries: bool = False
    suggested: bool = False  # built from packages' suggestions
    retired: bool = False  # no package suggests it any more; it grants nothing
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @property
    def platform(self) -> bool:
        return self.container_id is None

    def grants(self) -> set[str]:
        return set() if self.retired else {*self.permissions, *self.added_permissions}


@dataclass
class Assignment:
    id: UUID
    person_id: UUID
    container_id: UUID
    role_id: UUID
    status: str = ACTIVE
    effective_from: datetime | None = None
    effective_until: datetime | None = None
    origin: str = "grant"
    assigned_by: UUID | None = None
    revoked_by: UUID | None = None
    reason: str = ""
    created_at: datetime | None = None
    changed_at: datetime | None = None

    def is_effective(self, now: datetime) -> bool:
        return (self.status == ACTIVE and (self.effective_from is None or self.effective_from <= now)
                and (self.effective_until is None or now < self.effective_until))


@dataclass
class Relationship:
    """Who owns one record, and who works on it with them."""

    id: UUID
    resource: str
    resource_id: str
    container_id: UUID
    owner_id: UUID | None = None
    collaborators: list[UUID] = field(default_factory=list)
    status: str = OWNED
    previous_owner_id: UUID | None = None
    orphaned_at: datetime | None = None
    created_at: datetime | None = None
    changed_at: datetime | None = None

    def relations_of(self, person_id: UUID) -> set[str]:
        found = set()
        if self.status == OWNED and self.owner_id == person_id:
            found.add(OWNER)
        if person_id in self.collaborators:
            found.add(COLLABORATOR)
        return found


@dataclass
class Entitlements:
    container_id: UUID
    keys: list[str] = field(default_factory=list)
    changed_at: datetime | None = None
