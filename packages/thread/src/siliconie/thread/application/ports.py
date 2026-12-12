"""Thread's ports: its store, the plug-in a subject's package writes, and small helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Invalid, Mode, NotEntitled, NotFound, contract, push, registry

from siliconie.authority.interface import api as authority

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Attachments, Messages, Participants, Threads


@contract
class Store(Contract):
    name = "thread.store"
    mode = Mode.ONE

    threads: Threads
    participants: Participants
    messages: Messages
    attachments: Attachments


@contract
class Subject(Contract):
    """Something another package owns that people talk about in a thread, such as a build request: the package
    plugs one in for its ``type`` and says who takes part. ``ctx`` is the asking person's."""

    name = "thread.subject"
    mode = Mode.ALL
    type: str = ""

    def place(self, ctx: Any, subject_id: str) -> UUID | None:
        """The place the thread belongs in, or None when there is no such subject."""
        raise NotImplementedError

    def can_take_part(self, ctx: Any, subject_id: str) -> bool:
        """May the person in ``ctx`` read and write in the subject's thread? They join it when they first do."""
        raise NotImplementedError

    def can_moderate(self, ctx: Any, subject_id: str) -> bool:
        """May they pin messages and delete others' (staff who review the subject, say)?"""
        return False

    def people(self, ctx: Any, subject_id: str) -> list[UUID]:
        """Who is in the thread from the start, and told of new messages (the person who asked, say)."""
        return []

    def title(self, ctx: Any, subject_id: str) -> str:
        return ""

    def link(self, ctx: Any, subject_id: str) -> str:
        """Where the subject is seen, for notifications."""
        return ""


def store() -> Store:
    return registry.one("thread.store")


def subject_of(subject_type: str) -> Subject:
    for impl in registry.active("thread.subject"):
        if impl.type == subject_type:
            return impl
    raise NotFound(code="subject_type_unknown")


def now() -> datetime:
    return datetime.now(timezone.utc)


def as_uuid(value: Any) -> UUID:
    return value if isinstance(value, UUID) else UUID(str(value))


@contextmanager
def refusals() -> Iterator[None]:
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields={exc.field: exc.code}) from None
    except Refused as exc:
        raise Conflict(code=exc.code) from None


def licensed(place: UUID) -> None:
    """Refuse new conversations and messages in a place whose licence does not include threads."""
    if not authority.licensed(place, "thread"):
        raise NotEntitled()


def announce(thread_id: UUID, kind: str, data: dict[str, Any] | None = None, *, but: UUID | None = None,
             also: tuple[UUID, ...] = ()) -> None:
    """Push to everyone in a thread that it changed, once the change is kept: ``thread.message`` for a new
    message, ``thread.changed`` for anything else they should read again, ``thread.typing`` for who types.
    Apps that are not connected find the same through ``thread.wait``."""
    people = [p.person_id for p in store().participants.of_thread(thread_id) if p.active and p.person_id != but]
    push([*people, *also], kind, {"thread": str(thread_id), **(data or {})})
