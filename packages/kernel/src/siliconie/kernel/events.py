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


def event(name: str, *, version: int = 1, extends: str = ""):
    """Declare an event class. The class becomes a frozen dataclass.

    ``extends`` names a base event this one is a kind of, such as ``person.created`` extending ``actor.created``.
    The class must subclass the base's class, so it carries every base field, and listeners of the base hear it
    too, as an instance of the base."""

    def mark(cls: type) -> type:
        if not dataclasses.is_dataclass(cls) or "__dataclass_fields__" not in cls.__dict__:
            cls = dataclasses.dataclass(frozen=True, kw_only=True)(cls)
        cls.event_name = name  # type: ignore[attr-defined]
        cls.event_version = version  # type: ignore[attr-defined]
        cls.event_extends = extends  # type: ignore[attr-defined]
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

    def lineage(self, name: str) -> list[str]:
        """The event and the events it extends, nearest first."""
        out: list[str] = []
        current = name
        while current and current not in out:
            out.append(current)
            cls = self._types.get(current)
            current = getattr(cls, "event_extends", "") if cls is not None else ""
        return out

    def listeners(self, name: str) -> list[Callable[..., Any]]:
        """Who hears the event: its own listeners, then those of every event it extends."""
        out: list[Callable[..., Any]] = []
        for n in self.lineage(name):
            for fn in self._listeners.get(n, []):
                if fn not in out:
                    out.append(fn)
        return out

    def check(self) -> None:
        """Every event that extends another names one that is declared, and subclasses its class."""
        for name, cls in self._types.items():
            base = getattr(cls, "event_extends", "")
            if not base:
                continue
            parent = self._types.get(base)
            if parent is None:
                raise ConfigurationError(f"the event {name!r} extends {base!r}, which no installed package declares")
            if not issubclass(cls, parent):
                raise ConfigurationError(f"the event {name!r} extends {base!r}, so its class must subclass "
                                         f"{parent.__qualname__}")
            line = self.lineage(name)
            last = self._types.get(line[-1])
            if getattr(last, "event_extends", "") in line:
                raise ConfigurationError(f"the events {' > '.join(line)} extend one another in a circle")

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
