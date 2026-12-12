"""Container's events. They carry ids, codes and role names, never email addresses or invitation codes."""
from uuid import UUID

from siliconie.kernel import event


@event("container.created")
class Created:
    container: UUID
    parent: UUID | None
    kind: str
    creator: UUID | None
    template: str = ""
    entitlements: tuple[str, ...] = ()


@event("container.updated")
class Updated:
    container: UUID
    fields: tuple[str, ...]


@event("container.moved")
class Moved:
    container: UUID
    old_parent: UUID | None
    new_parent: UUID


@event("container.status_changed")
class StatusChanged:
    container: UUID
    status: str
    before: str


@event("container.member.joined")
class MemberJoined:
    """Authority grants ``roles`` (the container's default roles when empty) on this."""

    container: UUID
    member: UUID
    member_kind: str
    origin: str
    roles: tuple[str, ...] = ()


@event("container.member.left")
class MemberLeft:
    container: UUID
    member: UUID


@event("container.member.suspended")
class MemberSuspended:
    container: UUID
    member: UUID


@event("container.member.restored")
class MemberRestored:
    container: UUID
    member: UUID


@event("container.member.removed")
class MemberRemoved:
    container: UUID
    member: UUID


@event("container.invitation.created")
class InvitationCreated:
    container: UUID
    invitation: UUID
    type: str


@event("container.invitation.accepted")
class InvitationAccepted:
    container: UUID
    invitation: UUID
    member: UUID


@event("container.join_request.made")
class JoinRequestMade:
    container: UUID
    request: UUID
    person: UUID


@event("container.join_request.decided")
class JoinRequestDecided:
    container: UUID
    request: UUID
    person: UUID
    status: str


@event("container.template.built")
class TemplateBuilt:
    template: str
    container: UUID
    containers: tuple[UUID, ...]
    creator: UUID


@event("container.build.reviewed")
class BuildReviewed:
    """A build that waits for approval was submitted, sent back, resubmitted, approved, rejected or withdrawn."""

    build: UUID
    template: str
    person: UUID
    action: str
    status: str
    container: UUID | None = None
    note: str = ""  # what the person who took the step wrote
    by: UUID | None = None  # who took it
    parent: UUID | None = None  # where the place is to be built


ALL = [Created, Updated, Moved, StatusChanged, MemberJoined, MemberLeft, MemberSuspended, MemberRestored,
       MemberRemoved, InvitationCreated, InvitationAccepted, JoinRequestMade, JoinRequestDecided, TemplateBuilt,
       BuildReviewed]
