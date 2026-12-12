"""Thread's records. A thread is a conversation in a place: between two people (``direct``), among a group
(``group``), or about something another package owns (``subject``), such as a build request or a form answer, whose
package says who takes part. Messages are numbered in their thread, so apps sync and mark them read by number."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

DIRECT, GROUP, SUBJECT = "direct", "group", "subject"
KINDS = (DIRECT, GROUP, SUBJECT)

ACTIVE, ARCHIVED = "active", "archived"
LEFT, REMOVED = "left", "removed"

ADMIN, MODERATOR, MEMBER = "admin", "moderator", "member"
ROLES = (ADMIN, MODERATOR, MEMBER)

NOTIFY_ALL, NOTIFY_MENTIONS, NOTIFY_NONE = "all", "mentions", "none"
NOTIFY = (NOTIFY_ALL, NOTIFY_MENTIONS, NOTIFY_NONE)

# What a message holds. ``text`` may carry attachments; ``sticker`` is one sticker; ``shared`` points at something
# shared into the thread; ``system`` is said by the thread or the subject's package, not by a person.
TEXT, STICKER, SHARED, SYSTEM = "text", "sticker", "shared", "system"
MESSAGE_KINDS = (TEXT, STICKER, SHARED, SYSTEM)

IMAGE, VIDEO, VOICE, DOCUMENT = "image", "video", "voice", "document"
ATTACHMENT_KINDS = (IMAGE, VIDEO, VOICE, DOCUMENT)

TITLE_MAX = 100
DESCRIPTION_MAX = 1000
BODY_MAX = 4000
ATTACHMENTS_MAX = 10
WAVEFORM_MAX = 128
CLIENT_ID_MAX = 64
PREVIEW = 120


@dataclass
class Thread:
    id: UUID
    container_id: UUID
    kind: str
    title: str = ""
    description: str = ""
    subject_type: str = ""
    subject_id: str = ""
    direct_key: str = ""  # the two people of a direct thread, sorted: one direct thread per pair in a place
    broadcast: bool = False  # only admins post
    status: str = ACTIVE
    created_by: UUID | None = None
    last_seq: int = 0
    last_message_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None  # moves with anything an app should fetch again


@dataclass
class Participant:
    id: UUID
    thread_id: UUID
    container_id: UUID
    person_id: UUID
    role: str = MEMBER
    status: str = ACTIVE  # active, left or removed
    last_read_seq: int = 0
    muted: bool = False
    notify: str = NOTIFY_ALL
    joined_at: datetime | None = None
    left_at: datetime | None = None
    hidden_before: int = 0  # a direct thread's messages up to here were cleared for this person

    @property
    def active(self) -> bool:
        return self.status == ACTIVE


@dataclass
class Attachment:
    id: UUID
    message_id: UUID
    thread_id: UUID
    container_id: UUID
    file_id: UUID
    kind: str
    name: str
    content_type: str
    size: int
    duration_ms: int | None = None  # voice and video
    width: int | None = None  # pictures and video
    height: int | None = None
    waveform: list[int] = field(default_factory=list)  # a voice note's loudness, 0 to 100, for drawing it
    position: int = 0


@dataclass
class Message:
    id: UUID
    thread_id: UUID
    container_id: UUID
    seq: int
    kind: str
    sender_id: UUID | None = None  # None for the thread's own notes
    body: str = ""
    reply_to: UUID | None = None  # any message of the thread this answers
    forwarded_from: UUID | None = None  # the message this is a copy of, maybe in another thread
    sticker_id: UUID | None = None
    data: dict[str, Any] = field(default_factory=dict)  # a system note's code and values; what was shared
    mentions: list[str] = field(default_factory=list)  # people's ids
    client_id: str = ""  # the sending app's own id, so sending twice keeps one message
    edited_at: datetime | None = None
    deleted_at: datetime | None = None
    deleted_by: UUID | None = None
    pinned_at: datetime | None = None
    pinned_by: UUID | None = None
    created_at: datetime | None = None

    @property
    def deleted(self) -> bool:
        return self.deleted_at is not None
