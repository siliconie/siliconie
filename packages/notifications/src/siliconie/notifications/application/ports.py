"""Notifications' ports: the storage contract, the provider contract other packages implement to send a channel,
and small helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, ClassVar, Mapping

from siliconie.kernel import Conflict, Contract, Incoming, Invalid, Mode, contract, registry

from ..domain.errors import Blocked, Rejected
from ..domain.repositories import Devices, Dispatches, Notifications, Preferences


@contract
class Store(Contract):
    """Where notifications keep their records."""

    name = "notifications.store"
    mode = Mode.ONE

    notifications: Notifications
    devices: Devices
    preferences: Preferences
    dispatches: Dispatches


@dataclass(frozen=True)
class Outgoing:
    """A message for a provider to send. Each provider uses what suits its channel: email the subject and body,
    a phone push the subject, body and data, a text message the short ``text``."""

    channel: str
    subject: str  # the title of a push, the subject of an email
    body: str  # plain text; for email it already ends with the link
    text: str  # the whole message in a few lines, for SMS and chat apps
    link: str = ""
    data: Mapping[str, str] = field(default_factory=dict)  # for apps: id, type, link, container
    sensitive: bool = False  # it carries a sign-in code: never log it or keep it
    html: str = ""  # an email's HTML, in the place's look, beside the plain ``body``


@dataclass(frozen=True)
class Sent:
    provider_id: str = ""  # the provider's own id for the message, which its receipts name


@dataclass(frozen=True)
class Receipt:
    provider_id: str
    delivered: bool
    detail: str = ""  # the provider's reason, when it failed


class NotSetUp(Exception):
    """The provider has no credentials here: try the next one, and do not retry."""


class AddressGone(Exception):
    """The provider says this address will never work again (an app install it forgot): stop using it."""


@contract
class Provider(Contract):
    """A way of sending one channel: an SMS company, an email service, a push service. A provider package
    implements it and registers it as a plug-in of ``notifications.provider``; the notifications package finds
    every provider installed, routes each channel through the ones chosen for it, and keeps what became of each
    message. Read credentials with ``ctx.secret`` and ``ctx.settings``: ``ctx`` is in the container the message
    comes from, so a place can use its own account.

    ``send`` raises NotSetUp without credentials, AddressGone for an address that will never work, and anything
    else for a failure worth trying again. A provider with ``receipts`` takes its service's delivery reports at
    ``/hooks/notifications.<plugin name>`` in ``receive``, after checking they really come from the service."""

    name = "notifications.provider"
    mode = Mode.EACH

    channel: ClassVar[str] = ""  # "sms", "email", "push", "whatsapp"…, or "*" for every channel
    address: ClassVar[str] = ""  # "phone", "email" or "device"; empty: the channel's usual one
    label: ClassVar[str] = ""
    regions: ClassVar[tuple[str, ...]] = ()  # country codes it serves well; empty: anywhere
    receipts: ClassVar[bool] = False

    def ready(self, ctx: Any) -> bool:
        """Whether it has what it needs to send here (credentials, a sender id)."""
        return True

    def send(self, ctx: Any, to: str, message: Outgoing) -> Sent:
        raise NotImplementedError

    def receive(self, ctx: Any, incoming: Incoming) -> list[Receipt]:
        """Read a delivery report. Raise Forbidden when it does not prove it comes from the service."""
        raise NotImplementedError


def store() -> Store:
    return registry.one("notifications.store")


def providers() -> dict[str, Provider]:
    """The providers in use, by plug-in name, in the order they are installed or chosen."""
    return {p.plugin: p for p in registry.active("notifications.provider")}


def now() -> datetime:
    return datetime.now(timezone.utc)


@contextmanager
def refusals() -> Iterator[None]:
    """Turn the domain's refusals into the kernel's errors."""
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields={exc.field: exc.code}) from None
    except Blocked as exc:
        raise Conflict(exc.message or None, code=exc.code) from None
