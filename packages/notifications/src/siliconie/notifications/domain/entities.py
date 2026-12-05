"""Notifications' records: a notification, a person's device for phone push, and a person's choice to mute one
way of reaching them. Plain dataclasses; the standard library only."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

# Ways a notification reaches a person besides the inbox, which always has it (and open apps, which see it live).
PUSH, EMAIL, SMS = "push", "email", "sms"
CHANNELS = (PUSH, EMAIL, SMS)
DEFAULT_CHANNELS = (PUSH,)  # email and SMS only when the sender asks for them

# What became of one channel's delivery.
QUEUED, SENT, MUTED, NO_ADDRESS, NO_DEVICE, NOT_SET_UP, FAILED = (
    "queued", "sent", "muted", "no_address", "no_device", "not_set_up", "failed")

ANDROID, IOS, WEB = "android", "ios", "web"
PLATFORMS = (ANDROID, IOS, WEB)

EVERYTHING = "*"  # a preference about every type of notification


@dataclass
class Notification:
    """Something a person should know, kept in their inbox and sent the ways it asks for."""

    id: UUID
    recipient_id: UUID
    container_id: UUID  # where it comes from; links open there
    type: str  # what kind it is, such as "form.response.submitted": people mute by type
    title: str
    body: str = ""
    link: str = ""  # a path in the app, or an https address
    app: str = ""  # the app that opens it, for phone push; empty: any
    channels: list[str] = field(default_factory=list)
    sender_id: UUID | None = None
    scheduled_for: datetime | None = None
    released_at: datetime | None = None  # when it reached the inbox and went out
    read_at: datetime | None = None
    delivery: dict[str, str] = field(default_factory=dict)  # channel -> what became of it
    created_at: datetime | None = None

    @property
    def released(self) -> bool:
        return self.released_at is not None

    @property
    def read(self) -> bool:
        return self.read_at is not None


@dataclass
class Device:
    """One app on one phone or browser that can be sent push messages."""

    id: UUID
    person_id: UUID
    token: str  # the push service's address for this install
    platform: str
    app: str = ""  # which app this is; empty: it opens anything
    device_id: str = ""  # the same phone across apps, so a push goes to one app per phone
    name: str = ""
    last_seen_at: datetime | None = None
    created_at: datetime | None = None


@dataclass
class Preference:
    """A person's choice about one channel for notifications whose type starts with ``type_prefix``."""

    id: UUID
    person_id: UUID
    channel: str
    type_prefix: str  # "*" for every type
    enabled: bool
    changed_at: datetime | None = None
