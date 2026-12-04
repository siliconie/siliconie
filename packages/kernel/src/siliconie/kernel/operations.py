"""Commands and queries. A command changes something; a query reads. Both are declared with a name, a permission
and a typed input, and both run only through the pipeline."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Literal

from .errors import ConfigurationError
from .schema import input_type


@dataclass(frozen=True)
class Limit:
    """At most ``count`` calls per ``seconds``, counted per actor, per container or per network address."""

    count: int
    seconds: int
    per: Literal["actor", "container", "address"] = "actor"


@dataclass(frozen=True)
class Operation:
    name: str
    kind: Literal["command", "query"]
    handler: Callable[..., Any]
    permission: str
    input: type | None
    resource: str | None
    limits: tuple[Limit, ...]
    anonymous: bool
    internal: bool = False  # only the system actor may run it; never offered through generated interfaces
    audiences: tuple[str, ...] = ()  # the interfaces it belongs to; none means every interface

    @property
    def package(self) -> str:
        return self.name.split(".", 1)[0]


def _declare(kind: Literal["command", "query"], name: str, permission: str, resource: str | None,
             limits: tuple[Limit, ...] | list[Limit], anonymous: bool, internal: bool = False,
             audiences: tuple[str, ...] | list[str] = ()):
    if not permission:
        raise ConfigurationError(f"{name}: every operation names the permission it needs")

    def mark(fn: Callable[..., Any]) -> Callable[..., Any]:
        fn.operation = Operation(name=name, kind=kind, handler=fn, permission=permission,  # type: ignore[attr-defined]
                                 input=input_type(fn), resource=resource, limits=tuple(limits), anonymous=anonymous,
                                 internal=internal, audiences=tuple(audiences))
        return fn

    return mark


def command(name: str, *, permission: str, resource: str | None = None, limits: tuple[Limit, ...] = (),
            anonymous: bool = False, internal: bool = False, audiences: tuple[str, ...] | list[str] = ()):
    """Declare a command handler: ``def handler(ctx, data: InputDataclass) -> result``."""
    if anonymous and internal:
        raise ConfigurationError(f"{name}: an internal operation cannot be anonymous")
    return _declare("command", name, permission, resource, limits, anonymous, internal, audiences)


def query(name: str, *, permission: str, resource: str | None = None, limits: tuple[Limit, ...] = (),
          anonymous: bool = False, audiences: tuple[str, ...] | list[str] = ()):
    """Declare a query handler: ``def handler(ctx, data: InputDataclass) -> result``."""
    return _declare("query", name, permission, resource, limits, anonymous, audiences=audiences)


class Operations:
    def __init__(self) -> None:
        self._by_name: dict[str, Operation] = {}

    def register(self, op: Operation) -> None:
        known = self._by_name.get(op.name)
        if known is not None and known.handler is not op.handler:
            raise ConfigurationError(f"two operations are named {op.name!r}")
        self._by_name[op.name] = op

    def get(self, name: str) -> Operation | None:
        return self._by_name.get(name)

    def all(self) -> list[Operation]:
        return sorted(self._by_name.values(), key=lambda op: op.name)


operations = Operations()


def operation_of(fn: Any) -> Operation:
    op = getattr(fn, "operation", None)
    if not isinstance(op, Operation):
        raise ConfigurationError(f"{fn!r} is not marked with @command or @query")
    return op
