"""Identity's ports: the contracts its storage and password hashing are plugged in through, and small helpers
the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone

from siliconie.kernel import Contract, Invalid, Mode, contract, registry
from siliconie.kernel.vault import digest as _digest

from ..domain.errors import Rejected
from ..domain.repositories import (ApiKeys, Challenges, Credentials, Handles, Identifiers, Links, People,
                                   PersonalTokens,
                                   RepresentedActors, ServiceAccounts, Sessions)


@contract
class Store(Contract):
    """Where identity keeps its records. Infrastructure brings the Django store; a test or an install may bring
    another that meets the same repository protocols."""

    name = "identity.store"
    mode = Mode.ONE

    people: People
    handles: Handles
    actors: RepresentedActors
    identifiers: Identifiers
    credentials: Credentials
    links: Links
    challenges: Challenges
    sessions: Sessions
    service_accounts: ServiceAccounts
    api_keys: ApiKeys
    personal_tokens: PersonalTokens


@contract
class PasswordHasher(Contract):
    """Hashes and checks passwords. The default is Argon2id."""

    name = "identity.password_hasher"
    mode = Mode.ONE

    def hash(self, password: str) -> str:
        raise NotImplementedError

    def check(self, password: str, encoded: str | None) -> bool:
        """Whether the password matches. With no stored hash the same work is done, and the answer is False."""
        raise NotImplementedError

    def current(self, encoded: str) -> bool:
        """Whether a stored hash uses the current scheme."""
        raise NotImplementedError


def store() -> Store:
    return registry.one("identity.store")


def hasher() -> PasswordHasher:
    return registry.one("identity.password_hasher")


def now() -> datetime:
    return datetime.now(timezone.utc)


def digest(purpose: str, value: str) -> str:
    """A keyed digest for a token or code identity looks up but never keeps."""
    return _digest(f"identity.{purpose}", value)


@contextmanager
def as_invalid() -> Iterator[None]:
    """Turn a domain rule's refusal into the kernel's Invalid."""
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields={exc.field: exc.code}) from None
