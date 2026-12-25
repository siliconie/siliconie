"""AI's ports: its store, the providers that answer, and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, ClassVar
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Consents, Drafts


@contract
class Store(Contract):
    """Where ai keeps its records. Infrastructure brings the Django store."""

    name = "ai.store"
    mode = Mode.ONE

    consents: Consents
    drafts: Drafts


@dataclass(frozen=True)
class Ask:
    """What a provider is asked: instructions (the system prompt) and the person's text."""

    system: str
    prompt: str
    max_tokens: int = 4000
    images: tuple[tuple[str, bytes], ...] = ()  # [(content type, bytes)] to read, sent before the prompt


@dataclass(frozen=True)
class Answer:
    text: str
    model: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    stop: str = "done"  # done; cut_off when it ran out of room; refused when the provider declined


class NotSetUp(Exception):
    """The provider has no key here: try the next, and don't retry."""


class Unavailable(Exception):
    """The provider failed for now (down, busy, a timeout): try the next. ``str(exc)`` says why, without secrets."""


@contract
class Provider(Contract):
    """An AI service that writes text: Claude, Gemini, ChatGPT. A provider package implements it and registers it
    as a plug-in of ``ai.provider``; ai asks the first one ready, in the order the setting ``ai.providers`` gives
    (a place may set its own), and the next when one is unavailable.

    Read keys with ``ctx.secret`` and ``ctx.settings``: ``ctx`` is in the place asking, so a place may use its own
    key. Raise NotSetUp without a key, Unavailable for a failure worth trying elsewhere. Never log or return the
    text or the key."""

    name = "ai.provider"
    mode = Mode.EACH

    label: ClassVar[str] = ""

    def ready(self, ctx: Any) -> bool:
        return True

    def answer(self, ctx: Any, ask: Ask) -> Answer:
        raise NotImplementedError


def store() -> Store:
    return registry.one("ai.store")


def providers() -> dict[str, Provider]:
    return {p.plugin or type(p).__name__: p for p in registry.active("ai.provider")}


def now() -> datetime:
    return datetime.now(timezone.utc)


def as_uuid(value: Any, field: str) -> UUID | None:
    if value in (None, ""):
        return None
    try:
        return value if isinstance(value, UUID) else UUID(str(value))
    except ValueError:
        raise Rejected(field, "invalid") from None


@contextmanager
def refusals() -> Iterator[None]:
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields={exc.field: exc.code}) from None
    except Refused as exc:
        if exc.code.startswith("no_such_"):
            raise NotFound(code=exc.code) from None
        raise Conflict(code=exc.code) from None
