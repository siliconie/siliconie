"""Notifications' ports: the storage contract, the push contract, and small helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from siliconie.kernel import Conflict, Contract, Invalid, Mode, contract, registry

from ..domain.entities import Device
from ..domain.errors import Blocked, Rejected
from ..domain.repositories import Devices, Notifications, Preferences


@contract
class Store(Contract):
    """Where notifications keep their records."""

    name = "notifications.store"
    mode = Mode.ONE

    notifications: Notifications
    devices: Devices
    preferences: Preferences


@dataclass(frozen=True)
class PushMessage:
    title: str
    body: str
    data: dict[str, str]  # what the app needs to open it: id, type, link, container


class NotSetUp(Exception):
    """The push service has no credentials here: nothing to retry."""


class TokenGone(Exception):
    """The push service no longer knows this install: forget the device."""


@contract
class Push(Contract):
    """Sends a push message to one app install. Raise TokenGone for an install the service has forgotten,
    NotSetUp when there are no credentials, and anything else to have the delivery retried."""

    name = "notifications.push"
    mode = Mode.ONE

    def send(self, ctx: Any, device: Device, message: PushMessage) -> None:
        raise NotImplementedError


def store() -> Store:
    return registry.one("notifications.store")


def push() -> Push:
    return registry.one("notifications.push")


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
