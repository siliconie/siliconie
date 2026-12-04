"""Events: facts that happened, published through the outbox in the same transaction as the change.

    @event("notes.note.created")
    class NoteCreated:
        note: UUID
        title: str

    @on("notes.note.created")
    def index_note(ctx, e: NoteCreated): ...
"""
from __future__ import annotations

import dataclasses
from typing import Any, Callable

from .errors import ConfigurationError
from .schema import dump


def event(name: str, *, version: int = 1):
    """Declare an event class. The class becomes a frozen dataclass."""

    def mark(cls: type) -> type:
        if not dataclasses.is_dataclass(cls):
            cls = dataclasses.dataclass(frozen=True, kw_only=True)(cls)
        cls.event_name = name  # type: ignore[attr-defined]
        cls.event_version = version  # type: ignore[attr-defined]
        return cls

    return mark


def on(name: str):
    """Declare a listener for the event ``name``. Listeners run at least once, so they must be idempotent."""

    def mark(fn: Callable[..., Any]) -> Callable[..., Any]:
        fn.listens_to = name  # type: ignore[attr-defined]
        return fn

    return mark


def listener_id(fn: Callable[..., Any]) -> str:
    return f"{fn.__module__}.{fn.__qualname__}"


class Events:
    def __init__(self) -> None:
        self._types: dict[str, type] = {}
        self._listeners: dict[str, list[Callable[..., Any]]] = {}

    def declare(self, cls: type) -> None:
        name = getattr(cls, "event_name", "")
        if not name:
            raise ConfigurationError(f"{cls.__qualname__} is not marked with @event")
        known = self._types.get(name)
        if known is not None and known is not cls:
            raise ConfigurationError(f"two events are named {name!r}")
        self._types[name] = cls

    def listen(self, fn: Callable[..., Any]) -> None:
        name = getattr(fn, "listens_to", "")
        if not name:
            raise ConfigurationError(f"{fn!r} is not marked with @on")
        found = self._listeners.setdefault(name, [])
        if fn not in found:
            found.append(fn)

    def type(self, name: str) -> type | None:
        return self._types.get(name)

    def listeners(self, name: str) -> list[Callable[..., Any]]:
        return list(self._listeners.get(name, []))

    def names(self) -> list[str]:
        return sorted(self._types)


events = Events()


def publish(ctx: Any, ev: Any) -> None:
    from .contracts import registry

    name = getattr(type(ev), "event_name", "")
    if events.type(name) is not type(ev):
        raise ConfigurationError(f"{type(ev).__qualname__} is not a declared event")
    registry.one("kernel.event_bus").publish(ctx, name, type(ev).event_version, dump(ev))


def deliver(limit: int = 100) -> int:
    """Hand pending events to their listeners. The built-in bus also does this after each commit."""
    from .contracts import registry

    return registry.one("kernel.event_bus").deliver(limit)
