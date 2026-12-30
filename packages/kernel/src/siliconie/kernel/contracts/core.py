"""The contracts the kernel itself calls. The pipeline calls these on every request; packages implement them.

- Authentication, container directory and authorizer are implemented by the identity, container and authority
  packages. The kernel defines them because the pipeline must call them.
- Audit sink, event bus, rate limiter and idempotency store have built-in implementations in the kernel.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import logging
from collections.abc import Iterable
from typing import TYPE_CHECKING, Any, Mapping
from uuid import UUID

from ..refs import ActorRef, ContainerRef, ResourceRef
from .registry import Contract, Mode, contract

if TYPE_CHECKING:
    from ..audit import AuditEntry
    from ..context import Context


@dataclass(frozen=True)
class Credentials:
    """What a request carries to prove its actor: header-like values (such as ``authorization``) and the
    caller's network address."""

    values: Mapping[str, str] = field(default_factory=dict)
    address: str = ""

    def get(self, name: str, default: str = "") -> str:
        return self.values.get(name.lower(), default)


@contract
class Authentication(Contract):
    """Proves who the actor is. Implementations are tried in order; the first that recognises the credentials
    answers. Return ``None`` when the credentials are not yours; raise ``Unauthenticated`` when they are yours
    but wrong."""

    name = "kernel.authentication"
    mode = Mode.FIRST

    def authenticate(self, credentials: Credentials) -> ActorRef | None:
        raise NotImplementedError


@contract
class ContainerDirectory(Contract):
    """Finds a container and its path to the root."""

    name = "kernel.container_directory"
    mode = Mode.ONE

    def resolve(self, container_id: UUID) -> ContainerRef | None:
        raise NotImplementedError

    def platform(self) -> ContainerRef | None:
        """The platform's own place, which places standing on their own (their own root) fall back to for what
        staff set once, such as the look of emails. None where the directory cannot tell."""
        return None


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str = ""
    by: str = ""  # which rule decided, if the authorizer says; the pipeline puts the authorizer's name in front
    code: str = ""  # for a refusal: the error code the client sees, such as "second_factor_required"
    audit: bool = False  # keep an audit entry even for a read, such as platform staff reading inside a place
    tell: bool = False  # a change it allows is told to the place (``kernel.change.told``): staff acting inside it


ALLOW = Decision(True)
DENY = Decision(False)


@contract
class Authorizer(Contract):
    """Decides whether an actor may use a permission, on a resource, in a container.

    Every active authorizer is asked. ``None`` means no opinion. Any refusal wins; if nobody allows, the answer
    is no.
    """

    name = "kernel.authorizer"
    mode = Mode.ALL

    def decide(self, ctx: Context, permission: str, resource: ResourceRef | None) -> Decision | None:
        raise NotImplementedError

    def filter(self, ctx: Context, permission: str, rows: Any) -> Any:
        """Narrow a query to the rows this actor may see. The default allows all rows or none."""
        decision = self.decide(ctx, permission, None)
        if decision is None or decision.allowed:
            return rows
        return rows.none()


@contract
class Entitlements(Contract):
    """Decides whether a container's entitlements include an operation. ``None`` means no opinion; with no
    entitlements package installed, everything is included."""

    name = "kernel.entitlements"
    mode = Mode.ALL

    def entitled(self, ctx: Context, operation: str) -> bool | None:
        raise NotImplementedError


@contract
class AuditSink(Contract):
    """Stores audit entries. Append-only."""

    name = "kernel.audit_sink"
    mode = Mode.ONE

    def write(self, entry: AuditEntry) -> None:
        raise NotImplementedError

    def verify(self, chain: UUID) -> bool:
        raise NotImplementedError


@contract
class EventBus(Contract):
    """Carries events from the command that caused them to their listeners, at least once."""

    name = "kernel.event_bus"
    mode = Mode.ONE

    def publish(self, ctx: Context, name: str, version: int, payload: dict[str, Any]) -> UUID:
        raise NotImplementedError

    def deliver(self, limit: int = 100) -> int:
        """Hand pending events to their listeners. Returns how many events were completed."""
        raise NotImplementedError


@contract
class RateLimiter(Contract):
    """Counts hits per key within a window."""

    name = "kernel.rate_limiter"
    mode = Mode.ONE

    def hit(self, key: str, limit: int, seconds: int) -> bool:
        """Count one hit. Return False when the limit is already reached."""
        raise NotImplementedError


@contract
class Cache(Contract):
    """Short-lived values. Keys that hold container data MUST include the container's id (see ``cache_key``)."""

    name = "kernel.cache"
    mode = Mode.ONE

    def get(self, key: str) -> Any | None:
        raise NotImplementedError

    def set(self, key: str, value: Any, seconds: int) -> None:
        raise NotImplementedError

    def delete(self, key: str) -> None:
        raise NotImplementedError

    def incr(self, key: str) -> int:
        """Add one to a counter, starting from 1, and return it. Counters never expire on their own."""
        raise NotImplementedError

    def clear(self) -> None:
        raise NotImplementedError


@contract
class IdempotencyStore(Contract):
    """Remembers the response to a write by its idempotency key, so a repeat returns the first response."""

    name = "kernel.idempotency"
    mode = Mode.ONE

    def recall(self, ctx: Context, key: str, operation: str, fingerprint: str) -> Any | None:
        """The stored response, or None. Raise ``Conflict`` when the key was used for a different request."""
        raise NotImplementedError

    def remember(self, ctx: Context, key: str, operation: str, fingerprint: str, response: Any) -> None:
        raise NotImplementedError


@dataclass(frozen=True)
class Incoming:
    """A request an outside service sent to ``/hooks/<name>``, such as a delivery receipt: its raw body and
    headers, for the receiver to check (a signature, a shared secret) before it trusts anything in it."""

    name: str
    body: bytes
    headers: Mapping[str, str]
    query: Mapping[str, str]


@contract
class Inbound(Contract):
    """Receives requests outside services send to ``/hooks/<name>``. Each receiver names the hooks it takes,
    by prefix: "notifications" takes ``notifications`` and ``notifications.bong_sms``. It runs as the system
    actor at the platform's root, so it must check the request itself; answer an HTTP status."""

    name = "kernel.inbound"
    mode = Mode.EACH
    prefix: str = ""

    def takes(self, hook: str) -> bool:
        return hook == self.prefix or hook.startswith(self.prefix + ".")

    def receive(self, ctx: Context, incoming: Incoming) -> int:
        raise NotImplementedError


def receiver_for(hook: str) -> Inbound | None:
    from .registry import registry

    for impl in registry.active("kernel.inbound"):
        if impl.prefix and impl.takes(hook):
            return impl
    return None


@dataclass(frozen=True)
class Upload:
    """File bytes a client sends to ``/files/<name>/<token>``. ``stream`` is read once; ``length`` is the size
    the client declared, when it did."""

    name: str
    token: str
    stream: Any  # a binary file-like object
    length: int | None
    content_type: str


@dataclass(frozen=True)
class Download:
    """File bytes to send back from ``/files/<name>/<token>``."""

    stream: Any  # a binary file-like object, closed once sent
    content_type: str
    size: int | None
    filename: str
    inline: bool = False  # shown in the browser rather than saved; only for types that cannot run script


@contract
class Transfer(Contract):
    """Moves file bytes in and out at ``/files/<prefix>/<token>``, for a package that keeps files. The token is
    the package's own: it hands out links with a signed, short-lived token and checks it here, so the transport
    needs no session. Each transfer names the links it takes by ``prefix``."""

    name = "kernel.transfer"
    mode = Mode.EACH
    prefix: str = ""

    def receive(self, upload: Upload) -> int:
        """Store the bytes of an upload. Answer an HTTP status."""
        raise NotImplementedError

    def send(self, name: str, token: str) -> Download | None:
        """The bytes a download link points at, or None when the link is not valid (or no longer)."""
        raise NotImplementedError


def transfer_for(name: str) -> Transfer | None:
    from .registry import registry

    for impl in registry.active("kernel.transfer"):
        if impl.prefix and impl.prefix == name:
            return impl
    return None


@contract
class Push(Contract):
    """Tells people something the moment it happens, such as a new message, over a live connection. Best effort:
    whatever is pushed must also be readable another way, because a person may have no connection open. With no
    push package installed, nothing is pushed."""

    name = "kernel.push"
    mode = Mode.ALL

    def push(self, people: Iterable[UUID], kind: str, data: Mapping[str, Any]) -> None:
        """Send ``kind`` and ``data`` (small, JSON-safe, nothing secret) to each of ``people``."""
        raise NotImplementedError


_log = logging.getLogger("siliconie.push")


def push(people: Iterable[UUID], kind: str, data: Mapping[str, Any] | None = None) -> None:
    """Push to people once the current transaction commits, through every push plug-in. A failure is logged and
    never raised: pushing only hurries along what people can read anyway."""
    from django.db import transaction

    from .registry import registry

    who = list(dict.fromkeys(people))
    if not who:
        return
    body = dict(data or {})

    def go() -> None:
        for impl in registry.active("kernel.push"):
            try:
                impl.push(who, kind, body)
            except Exception:  # noqa: BLE001 - a lost push must not undo or fail the change it reports
                _log.exception("pushing %s failed", kind)

    transaction.on_commit(go)
