"""The context of one request: who acts, in which container, and when. The pipeline builds it once, after
authentication and container resolution, and binds it for the handler."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Iterator
from uuid import UUID

from .refs import ActorRef, ContainerRef


@dataclass
class AuditNotes:
    """What a handler tells the audit entry: the names of fields it changed, and the id of a record it made."""

    changed: set[str] = field(default_factory=set)
    resource_id: str = ""


@dataclass(frozen=True)
class Context:
    actor: ActorRef
    container: ContainerRef
    request_id: UUID
    now: datetime
    channel: str = "python"
    locale: str = "en"
    operation: str = ""
    audience: str = ""  # the interface the request came through, such as "member"; empty when called directly
    address: str = ""  # the caller's network address, as the request carried it
    user_agent: str = ""  # what the caller says it is, such as a browser's User-Agent; shortened, never trusted
    notes: AuditNotes = field(default_factory=AuditNotes, compare=False, repr=False)

    def changed(self, *fields: str, resource: Any = None) -> None:
        """Record what this command changed, for its audit entry: field names only, never values."""
        self.notes.changed.update(fields)
        if resource is not None:
            self.notes.resource_id = str(resource)

    def settings(self, key: str) -> Any:
        """The value of a declared setting, resolved for this context's container; for a personal setting, the
        acting person's own value where they set one."""
        from .settings import resolve

        person = self.actor.id if self.actor is not None and not self.actor.anonymous and not self.actor.system \
            else None
        return resolve(key, self.container, actor=person)

    def secret(self, name: str) -> str | None:
        """A secret's value for this context's container: its own, or the nearest ancestor's. Never return it
        from an operation, log it, or put it in an event."""
        from .vault import read_secret

        return read_secret(self.container, name)

    def emit(self, event: Any) -> None:
        """Publish an event. Inside a command it is written to the outbox in the command's transaction."""
        from .events import publish

        publish(self, event)


_current: ContextVar[Context | None] = ContextVar("siliconie_context", default=None)


def current() -> Context:
    ctx = _current.get()
    if ctx is None:
        raise RuntimeError("no Siliconie context is active: run this inside a command, query or listener")
    return ctx


def current_or_none() -> Context | None:
    return _current.get()


@contextmanager
def bind(ctx: Context) -> Iterator[Context]:
    token = _current.set(ctx)
    try:
        yield ctx
    finally:
        _current.reset(token)
