"""Container's records. Field names are the storage's column names, so the store maps them one to one."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

# Container status
ACTIVE, SUSPENDED, ARCHIVED = "active", "suspended", "archived"
NOWHERE, ANYWHERE, KINDS = "nowhere", "anywhere", "kinds"
INSIDE = (NOWHERE, ANYWHERE, KINDS)  # where a template may be built inside other places
CONTAINER_STATUSES = (ACTIVE, SUSPENDED, ARCHIVED)

# Visibility
PUBLIC, PROTECTED, PRIVATE = "public", "protected", "private"
VISIBILITIES = (PUBLIC, PROTECTED, PRIVATE)

# Membership status (ACTIVE and SUSPENDED as above)
LEFT, REMOVED = "left", "removed"
MEMBER_STATUSES = (ACTIVE, SUSPENDED, LEFT, REMOVED)

# How someone came to be a member
CREATOR, JOINED, INVITED, REQUESTED, ADDED, SIGNED_UP, IMPORTED = (
    "creator", "joined", "invitation", "request", "added", "sign_up", "imported")

# Invitations
EMAIL, ACTOR, LINK = "email", "actor", "link"
INVITATION_TYPES = (EMAIL, ACTOR, LINK)
PENDING, ACCEPTED, DECLINED, CANCELLED, EXPIRED = "pending", "accepted", "declined", "cancelled", "expired"

# Join requests (PENDING as above)
APPROVED, REJECTED, WITHDRAWN = "approved", "rejected", "withdrawn"

# Template builds (PENDING, REJECTED and WITHDRAWN as above). A build sent back waits for its applicant.
BUILT, RETURNED = "built", "returned"
# What happened to a build, in its history
SUBMITTED, RESUBMITTED, APPROVE, REJECT, RETURN, WITHDRAW = (
    "submitted", "resubmitted", "approved", "rejected", "returned", "withdrawn")


@dataclass
class Kind:
    """What a container is. Kinds form a taxonomy: ``parent`` is the code of a broader kind. An abstract kind is
    never created; it stands for every kind below it in rules. ``parents`` lists the kinds a container of this
    kind may sit under (any kind when empty); ``isolates`` makes it its own data boundary."""

    id: UUID
    code: str
    name: str
    parent: str | None = None
    abstract: bool = False
    can_be_root: bool = False
    parents: list[str] = field(default_factory=list)
    isolates: bool = False
    defaults: dict[str, Any] = field(default_factory=dict)  # settings given to each new container of this kind
    status: str = ACTIVE
    package: str = ""  # the package that ships it; staff cannot archive it
    created_at: datetime | None = None

    @property
    def active(self) -> bool:
        return self.status == ACTIVE


@dataclass
class Container:
    id: UUID
    kind: str
    path: list[UUID]
    slug: str
    name: str
    parent_id: UUID | None = None
    display_name: str = ""
    description: str = ""
    visibility: str = PROTECTED
    status: str = ACTIVE
    avatar_file_id: UUID | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    origin_type: str = ""
    origin_id: str = ""
    origin_version: int | None = None
    actor_id: UUID | None = None  # the represented actor that stands for it
    created_by: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    version: int = 1

    @property
    def active(self) -> bool:
        return self.status == ACTIVE

    @property
    def is_root(self) -> bool:
        return self.parent_id is None


@dataclass
class Membership:
    id: UUID
    container_id: UUID
    member_id: UUID
    member_kind: str = "person"
    status: str = ACTIVE
    origin: str = JOINED
    origin_id: str = ""
    joined_at: datetime | None = None
    ended_at: datetime | None = None
    changed_by: UUID | None = None

    @property
    def active(self) -> bool:
        return self.status == ACTIVE


@dataclass
class Invitation:
    """An offer to join. Only a digest of its code is kept."""

    id: UUID
    container_id: UUID
    type: str
    code_digest: str
    roles: list[str] = field(default_factory=list)
    email: str = ""
    invitee_id: UUID | None = None
    status: str = PENDING
    uses: int = 0
    max_uses: int | None = 1  # None: until it expires or is cancelled
    expires_at: datetime | None = None
    created_by: UUID | None = None
    created_at: datetime | None = None
    closed_at: datetime | None = None


@dataclass
class JoinRequest:
    id: UUID
    container_id: UUID
    person_id: UUID
    status: str = PENDING
    note: str = ""
    created_at: datetime | None = None
    decided_at: datetime | None = None
    decided_by: UUID | None = None


@dataclass
class Template:
    """A blueprint of a container tree. Its children are other templates."""

    id: UUID
    code: str
    name: str
    kind: str
    description: str = ""
    visibility: str = PROTECTED
    settings: dict[str, Any] = field(default_factory=dict)
    entitlements: list[str] = field(default_factory=list)
    needs_approval: bool = False
    requirements: dict[str, Any] = field(default_factory=dict)  # requirement key -> its options
    standalone: bool = False  # may be built on its own, as a root
    inside: str = "anywhere"  # where it may be built inside other places: nowhere, anywhere, or kinds
    parents: list[str] = field(default_factory=list)  # with ``kinds``: the kinds of place it may go inside
    status: str = ACTIVE
    version: int = 1
    created_at: datetime | None = None


@dataclass
class TemplateChild:
    id: UUID
    template_id: UUID
    child_id: UUID
    order: int = 0
    name: str = ""  # the child container's name; the child template's name when empty


@dataclass
class Build:
    """A request to build a template, kept while it waits for approval."""

    id: UUID
    template_id: UUID
    person_id: UUID
    name: str = ""
    slug: str = ""
    parent_id: UUID | None = None
    status: str = PENDING
    container_id: UUID | None = None
    created_at: datetime | None = None
    decided_at: datetime | None = None
    decided_by: UUID | None = None
    # requirement key -> what its plug-in kept, such as which answer to an application form
    evidence: dict[str, Any] = field(default_factory=dict)
    note: str = ""  # the latest note from staff, shown to the applicant


@dataclass
class BuildNote:
    """One step in a build's review: submitted, sent back, resubmitted, approved, rejected or withdrawn, with what
    the person who took it wrote."""

    id: UUID
    build_id: UUID
    action: str
    person_id: UUID | None = None
    note: str = ""
    created_at: datetime | None = None
