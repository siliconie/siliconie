"""Engagement's events. Each is emitted in the target's place once the change is saved. ``target_type`` and
``target_id`` say what was engaged with; the target's own package listens for the types it owns."""
from uuid import UUID

from siliconie.kernel import event


@event("engagement.reaction.added")
class ReactionAdded:
    """Someone reacted: ``kind`` is ``emoji`` or ``sticker``, ``value`` the emoji or the sticker's id. ``replaced`` is
    the reaction it switched from, if any."""

    target_type: str
    target_id: str
    container: UUID
    person: UUID
    kind: str
    value: str
    replaced: str = ""


@event("engagement.reaction.removed")
class ReactionRemoved:
    target_type: str
    target_id: str
    container: UUID
    person: UUID
    kind: str
    value: str


@event("engagement.rating.set")
class RatingSet:
    """Someone rated, or changed their rating (``previous`` is 0 when it is new)."""

    target_type: str
    target_id: str
    container: UUID
    person: UUID
    value: int
    previous: int = 0


@event("engagement.rating.replied")
class RatingReplied:
    """A target's moderator replied to a rating; ``person`` is who rated."""

    target_type: str
    target_id: str
    container: UUID
    person: UUID
    by: UUID


@event("engagement.rating.removed")
class RatingRemoved:
    target_type: str
    target_id: str
    container: UUID
    person: UUID
    value: int


@event("engagement.bookmark.added")
class BookmarkAdded:
    target_type: str
    target_id: str
    container: UUID
    person: UUID
    collection: str = ""


@event("engagement.bookmark.removed")
class BookmarkRemoved:
    target_type: str
    target_id: str
    container: UUID
    person: UUID


@event("engagement.follow.added")
class FollowAdded:
    target_type: str
    target_id: str
    container: UUID
    person: UUID


@event("engagement.follow.removed")
class FollowRemoved:
    target_type: str
    target_id: str
    container: UUID
    person: UUID


@event("engagement.shared")
class Shared:
    """Someone shared the target: to ``destination_type`` and ``destination_id`` (such as a thread), or outside the
    platform when both are empty."""

    share: UUID
    target_type: str
    target_id: str
    container: UUID
    person: UUID
    destination_type: str = ""
    destination_id: str = ""
    note: str = ""


@event("engagement.mentioned")
class Mentioned:
    """A person was named in a target, such as a message."""

    target_type: str
    target_id: str
    container: UUID
    person: UUID
    mentioned: UUID


@event("engagement.report.filed")
class ReportFiled:
    report: UUID
    target_type: str
    target_id: str
    container: UUID
    reporter: UUID
    reason: str


@event("engagement.report.decided")
class ReportDecided:
    """A moderator moved a report on: ``status`` is ``under_review``, ``resolved`` or ``dismissed``."""

    report: UUID
    target_type: str
    target_id: str
    container: UUID
    reporter: UUID
    status: str
    decided_by: UUID
    note: str = ""  # what the moderator wrote for the reporter


ALL = [ReactionAdded, ReactionRemoved, RatingSet, RatingReplied, RatingRemoved, BookmarkAdded, BookmarkRemoved, FollowAdded,
       FollowRemoved, Shared, Mentioned, ReportFiled, ReportDecided]
