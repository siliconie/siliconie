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

# Who a link gives a relation to.
PERSON, ROLE, MEMBERS = "person", "role", "members"
SUBJECTS = (PERSON, ROLE, MEMBERS)

# What happens to a departing member's records (the setting authority.ownership.on_leave).
ON_LEAVE = (HELD, ORPHANED, "keep")

OWNER_ROLE = "owner"
# What membership alone gives in a place, whatever roles someone holds there or none: opening it, seeing what they may
# do in it and what is installed. To keep a person out, suspend or remove them.
MEMBER_BASICS = frozenset({"container.read", "authority.access.read", "kernel.capabilities.read"})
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
    """One record authority knows of: who owns it, which place holds it, and the record above it, if any.
    Who else holds a relation to it is kept in links."""

    id: UUID
    resource: str
    resource_id: str
    container_id: UUID
    owner_id: UUID | None = None
    status: str = OWNED
    previous_owner_id: UUID | None = None
    orphaned_at: datetime | None = None
    parent_resource: str = ""
    parent_id: str = ""
    created_at: datetime | None = None
    changed_at: datetime | None = None

    @property
    def parent(self) -> tuple[str, str] | None:
        return (self.parent_resource, self.parent_id) if self.parent_resource else None

    def relations_of(self, person_id: UUID) -> set[str]:
        return {OWNER} if self.status == OWNED and self.owner_id == person_id else set()


@dataclass
class Link:
    """A relation to one record held by someone: a person, everyone holding a role in the record's place,
    or every member of a place."""

    id: UUID
    record_id: UUID
    container_id: UUID  # the record's, kept here to look links up by place
    relation: str
    subject_kind: str  # person, role or members
    subject_id: str  # a person's id, a role's code or a place's id
    created_by: UUID | None = None
    created_at: datetime | None = None


@dataclass
class Entitlements:
    container_id: UUID
    keys: list[str] = field(default_factory=list)
    changed_at: datetime | None = None


@dataclass
class Crossing:
    """A platform staff member's access to one place, opened with a reason for a short time. Only while one is
    open do their roles that cross boundaries count inside that place; each opening is told to its owners."""

    id: UUID
    person_id: UUID
    container_id: UUID  # the place: a container that is its own boundary
    reason: str
    opened_at: datetime
    until: datetime
    closed_at: datetime | None = None
    closed_by: UUID | None = None

    def is_open(self, now: datetime) -> bool:
        return self.closed_at is None and now < self.until


# Changes staff make inside a place that other platform staff hear of too, by the start of the operation's name:
# money, members and roles, keys, the place's state, its settings and secrets.
IMPORTANT_CHANGES = ("payments.", "wallet.", "finance.money", "finance.entry", "gateway.client", "service.",
                     "authority.", "container.", "membership.", "kernel.secret", "kernel.setting", "legacy.")
