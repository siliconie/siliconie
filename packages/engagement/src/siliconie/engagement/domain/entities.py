"""Engagement's records and the rules a target's owner sets. Engagement never knows what a target is: a target is a
type, ``"<package>.<thing>"`` such as ``thread.message``, and an id. The package that owns the type says who may see a
target, what may be done with it and who moderates it."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

# What people may do with a target. Ratings are never on unless the owner says so: a target type whose owner never
# heard of them must not grow stars. Comments are not engagement: a discussion under a target is a thread about it.
REACT, RATE, SHARE, MENTION, BOOKMARK, FOLLOW, REPORT = (
    "react", "rate", "share", "mention", "bookmark", "follow", "report")
ACTIONS = frozenset({REACT, RATE, SHARE, MENTION, BOOKMARK, FOLLOW, REPORT})
DEFAULT_ACTIONS = ACTIONS - {RATE}

EMOJI, STICKER = "emoji", "sticker"
REACTION_KINDS = (EMOJI, STICKER)

# Why someone reports a target; "other" needs details.
REPORT_REASONS = ("spam", "abuse", "harassment", "violence", "nudity", "misinformation", "copyright", "other")
OPEN, UNDER_REVIEW, RESOLVED, DISMISSED = "open", "under_review", "resolved", "dismissed"
REPORT_STATUSES = (OPEN, UNDER_REVIEW, RESOLVED, DISMISSED)
CLOSED = (RESOLVED, DISMISSED)

ACTIVE, ARCHIVED = "active", "archived"

TYPE_MAX, ID_MAX = 64, 128
EMOJI_MAX = 32
REVIEW_MAX = 2000
NOTE_MAX = 500
DETAILS_MAX = 4000
COLLECTION_MAX = 60
BATCH_MAX = 100


@dataclass(frozen=True)
class ReactionRules:
    """How people may react to a target."""

    max_per_person: int = 1  # with 1, pressing another reaction switches to it (when ``allow_change``)
    emojis: frozenset[str] = frozenset()  # when set, only these emoji (a feed that only has hearts)
    stickers: bool = True  # may people react with a sticker
    allow_remove: bool = True
    allow_change: bool = True


@dataclass(frozen=True)
class RatingRules:
    """A whole number from ``low`` to ``high``, with an optional written review."""

    low: int = 1
    high: int = 5
    reviews: bool = True
    review_max: int = REVIEW_MAX
    criteria: tuple[str, ...] = ()  # named parts rated on the same scale, such as ("taste", "service")


@dataclass(frozen=True)
class Rules:
    """What may be done with one target, as its owner says."""

    actions: frozenset[str] = DEFAULT_ACTIONS
    reactions: ReactionRules = field(default_factory=ReactionRules)
    ratings: RatingRules = field(default_factory=RatingRules)

    def allows(self, action: str) -> bool:
        return action in self.actions


@dataclass(frozen=True)
class Target:
    type: str
    id: str


@dataclass
class Reaction:
    id: UUID
    container_id: UUID
    target_type: str
    target_id: str
    person_id: UUID
    kind: str  # emoji | sticker
    value: str  # the emoji, or the sticker's id
    created_at: datetime | None = None


@dataclass
class Rating:
    id: UUID
    container_id: UUID
    target_type: str
    target_id: str
    person_id: UUID
    value: int
    review: str = ""
    created_at: datetime | None = None
    updated_at: datetime | None = None
    criteria: dict[str, int] = field(default_factory=dict)
    reply: str = ""  # from the target's moderators, such as the shop
    replied_by: UUID | None = None
    replied_at: datetime | None = None
    hidden: bool = False  # hidden by a moderator: not shown, not counted
    hidden_reason: str = ""
    hidden_by: UUID | None = None


@dataclass
class Bookmark:
    id: UUID
    container_id: UUID
    target_type: str
    target_id: str
    person_id: UUID
    collection: str = ""  # "" is unfiled
    created_at: datetime | None = None


@dataclass
class Follow:
    id: UUID
    container_id: UUID
    target_type: str
    target_id: str
    person_id: UUID
    created_at: datetime | None = None


@dataclass
class Share:
    id: UUID
    container_id: UUID
    target_type: str
    target_id: str
    person_id: UUID
    destination_type: str = ""  # where it was shared to, such as a thread; empty: outside (a copied link)
    destination_id: str = ""
    note: str = ""
    created_at: datetime | None = None


@dataclass
class Mention:
    """Someone named a person in a target, such as a message. The target's package records it."""

    id: UUID
    container_id: UUID
    target_type: str
    target_id: str
    person_id: UUID  # who mentioned
    mentioned_id: UUID
    created_at: datetime | None = None


@dataclass
class Report:
    id: UUID
    container_id: UUID
    target_type: str
    target_id: str
    reporter_id: UUID
    reason: str
    details: str = ""
    status: str = OPEN
    decided_by: UUID | None = None
    decided_at: datetime | None = None
    note: str = ""  # what the moderator decided, shown to the reporter
    created_at: datetime | None = None


@dataclass
class Counter:
    """A target's totals, kept with every change so pages of targets read cheaply."""

    target_type: str
    target_id: str
    container_id: UUID
    reactions: dict[str, int] = field(default_factory=dict)  # "emoji:👍" or "sticker:<id>" -> how many
    reactions_total: int = 0
    ratings: dict[str, int] = field(default_factory=dict)  # "4" -> how many gave 4
    ratings_count: int = 0
    ratings_sum: int = 0
    bookmarks: int = 0
    follows: int = 0
    shares: int = 0
    reports_open: int = 0
    updated_at: datetime | None = None


@dataclass
class StickerPack:
    """Stickers people react and write with. The platform's packs (kept at the root) are everyone's; a place's packs
    are for what happens in it and in the places inside it."""

    id: UUID
    container_id: UUID
    code: str
    name: str
    status: str = ACTIVE
    position: int = 0
    created_by: UUID | None = None
    created_at: datetime | None = None


@dataclass
class Sticker:
    id: UUID
    pack_id: UUID
    container_id: UUID
    name: str  # what it says, for search and for people who cannot see it
    file_id: UUID  # its picture, kept in storage
    emoji: str = ""  # the emoji it stands for, if any
    position: int = 0
    created_at: datetime | None = None
