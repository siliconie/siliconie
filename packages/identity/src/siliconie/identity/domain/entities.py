"""Identity's records, as plain data. Nothing here holds a secret in readable form: passwords and recovery codes
are hashed, codes and tokens are keyed digests, and authenticator-app secrets are sealed."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

ACTIVE, LOCKED, CLOSED, ARCHIVED = "active", "locked", "closed", "archived"
EMAIL, PHONE = "email", "phone"
PERSON, REPRESENTED = "person", "represented"  # who can own a handle


@dataclass
class Person:
    id: UUID
    created_at: datetime
    status: str = ACTIVE
    display_name: str = ""
    locale: str = "en"
    time_zone: str = "UTC"
    avatar_file_id: UUID | None = None  # a file kept by a documents package; identity never resolves it
    closed_at: datetime | None = None

    @property
    def active(self) -> bool:
        return self.status == ACTIVE


@dataclass
class RepresentedActor:
    """An actor that stands for something else, such as a container, so it can be named, shown and referred to
    like a person. It never signs in: people act for it, as authority allows. There is one per thing represented,
    ``(kind, represents)``."""

    id: UUID
    kind: str  # what is represented, such as "container"
    represents: str  # its id
    display_name: str
    created_at: datetime
    avatar_file_id: UUID | None = None
    status: str = ACTIVE


@dataclass
class Identifier:
    """An email address or phone number, normalised so each has one spelling, and unique across the platform."""

    id: UUID
    person_id: UUID
    kind: str
    value: str
    created_at: datetime
    verified_at: datetime | None = None

    @property
    def verified(self) -> bool:
        return self.verified_at is not None


@dataclass
class Credential:
    """One way a person proves themselves: a password hash, a sealed authenticator secret, recovery-code hashes."""

    id: UUID
    person_id: UUID
    method: str
    created_at: datetime
    data: dict[str, Any] = field(default_factory=dict)
    confirmed: bool = True
    last_used_at: datetime | None = None


@dataclass
class Link:
    """A person's account at an OpenID Connect provider, known by the provider's issuer and subject."""

    id: UUID
    person_id: UUID
    issuer: str
    subject: str
    provider: str  # the provider's name when it was linked
    created_at: datetime
    last_used_at: datetime | None = None


@dataclass
class Challenge:
    """A sign-in, sign-up, verification, recovery or step-up in progress."""

    id: UUID
    purpose: str
    method: str
    created_at: datetime
    expires_at: datetime
    person_id: UUID | None = None
    identifier_id: UUID | None = None
    session_id: UUID | None = None
    code_hash: str = ""
    proved: list[str] = field(default_factory=list)  # the methods proved so far
    audience: str = ""
    data: dict[str, Any] = field(default_factory=dict)
    used_at: datetime | None = None

    def open(self, now: datetime) -> bool:
        return self.used_at is None and self.expires_at > now


@dataclass
class Session:
    id: UUID
    person_id: UUID
    token_hash: str
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    idle_seconds: int
    audience: str = ""
    assurance: int = 1
    methods: list[str] = field(default_factory=list)
    device: str = ""
    address: str = ""
    ended_at: datetime | None = None

    def usable(self, now: datetime) -> bool:
        return (self.ended_at is None and self.expires_at > now
                and self.last_seen_at + timedelta(seconds=self.idle_seconds) > now)


@dataclass
class ServiceAccount:
    """A non-person actor that belongs to one container, and acts there through API keys."""

    id: UUID
    container_id: UUID
    name: str
    created_at: datetime
    created_by: UUID | None = None
    disabled_at: datetime | None = None


@dataclass
class ApiKey:
    id: UUID
    service_account_id: UUID
    prefix: str
    key_hash: str
    created_at: datetime
    expires_at: datetime
    label: str = ""
    created_by: UUID | None = None
    revoked_at: datetime | None = None
    last_used_at: datetime | None = None

    scopes: list[str] = field(default_factory=lambda: ["*"])

    def usable(self, now: datetime) -> bool:
        return self.revoked_at is None and self.expires_at > now


@dataclass
class PersonalToken:
    """A person's own access token, for scripts and tools. It acts as the person, within its scopes and, if
    given, one container and those below it."""

    id: UUID
    person_id: UUID
    prefix: str
    key_hash: str
    scopes: list[str]
    created_at: datetime
    expires_at: datetime
    label: str = ""
    container_id: UUID | None = None
    revoked_at: datetime | None = None
    last_used_at: datetime | None = None

    def usable(self, now: datetime) -> bool:
        return self.revoked_at is None and self.expires_at > now
