"""Storage's ports: the record store, the provider contract other packages implement to keep bytes, and small
helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, BinaryIO, ClassVar, Mapping

from siliconie.kernel import Contract, Invalid, Mode, contract, registry

from ..domain.errors import Rejected
from ..domain.repositories import Files


@contract
class Store(Contract):
    """Where storage keeps its records."""

    name = "storage.store"
    mode = Mode.ONE

    files: Files


@dataclass(frozen=True)
class Stored:
    size: int
    sha256: str = ""


@dataclass(frozen=True)
class Direct:
    """A provider's own upload link: the client sends the bytes there, straight to the provider."""

    url: str
    method: str = "PUT"
    headers: Mapping[str, str] = field(default_factory=dict)


class NotSetUp(Exception):
    """The provider has no credentials (or no place to write) here."""


class Missing(Exception):
    """Nothing is stored under that key."""


class TooLarge(Exception):
    """More bytes came than were allowed: nothing was kept."""


@contract
class Provider(Contract):
    """A place to keep file bytes: this server's disk, an S3-compatible bucket, another cloud's store. A provider
    package implements it and registers it as a plug-in of ``storage.provider``; the storage package finds every
    provider installed, sends new files to the first one ready (in the order the setting ``storage.providers``
    gives, which a place may set for itself), and remembers which provider holds each file.

    Read credentials with ``ctx.secret`` and ``ctx.settings``: ``ctx`` is in the place the file belongs to.
    Keys are made by storage: letters, digits, ``-`` and ``/``. A provider with ``direct`` hands out its own
    short-lived upload and download links, so the bytes never pass through the platform."""

    name = "storage.provider"
    mode = Mode.EACH

    label: ClassVar[str] = ""
    regions: ClassVar[tuple[str, ...]] = ()  # where it keeps data, such as ("EU",); empty: unknown or anywhere
    direct: ClassVar[bool] = False

    def ready(self, ctx: Any) -> bool:
        """Whether it has what it needs to keep files here."""
        return True

    def put(self, ctx: Any, key: str, stream: BinaryIO, content_type: str, max_bytes: int) -> Stored:
        """Keep the stream's bytes under ``key``, all or nothing. Raise TooLarge past ``max_bytes``."""
        raise NotImplementedError

    def open(self, ctx: Any, key: str) -> BinaryIO:
        """The bytes under ``key``, to read once. Raise Missing when there are none."""
        raise NotImplementedError

    def size(self, ctx: Any, key: str) -> int | None:
        """How many bytes are under ``key``, or None when there are none."""
        raise NotImplementedError

    def delete(self, ctx: Any, key: str) -> None:
        """Remove the bytes under ``key``; nothing there is not an error."""
        raise NotImplementedError

    def upload_link(self, ctx: Any, key: str, content_type: str, size: int, expires: int) -> Direct | None:
        """For a ``direct`` provider: where the client sends the bytes, for ``expires`` seconds."""
        return None

    def download_link(self, ctx: Any, key: str, filename: str, content_type: str, inline: bool,
                      expires: int) -> str | None:
        """For a ``direct`` provider: where the client fetches the bytes, for ``expires`` seconds."""
        return None


def store() -> Store:
    return registry.one("storage.store")


def providers() -> dict[str, Provider]:
    """The providers installed, by plug-in name, in the order they are installed."""
    return {p.plugin: p for p in registry.active("storage.provider")}


def now() -> datetime:
    return datetime.now(timezone.utc)


@contextmanager
def refusals() -> Iterator[None]:
    """Turn the domain's refusals into the kernel's errors."""
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields={exc.field: exc.code}) from None
