"""Proposals' ports: its store, who signs them off, and small helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Invalid, Mode, NotFound, contract, registry

from ..domain.entities import Proposal
from ..domain.errors import Refused, Rejected
from ..domain.repositories import Acceptances, Credits, People, Proposals, Reviews

SIGNOFF = "proposals.signoff"


@contract
class Store(Contract):
    """Where proposals keeps its records. Infrastructure brings the Django store."""

    name = "proposals.store"
    mode = Mode.ONE

    proposals: Proposals
    reviews: Reviews
    acceptances: Acceptances
    credits: Credits
    people: People


@contract
class SignOff(Contract):
    """Who must agree before a proposal can be accepted, in places that want that. Served through ``approvals`` where
    that is installed. An agreement is for the work as it was when asked."""

    name = SIGNOFF
    mode = Mode.ALL

    def wanted(self, ctx: Any, p: Proposal) -> bool:
        raise NotImplementedError

    def ask(self, ctx: Any, p: Proposal) -> None:
        """For the work as it is now, in place of an earlier question."""
        raise NotImplementedError

    def state(self, ctx: Any, p: Proposal) -> str:
        """``approved`` for the work as it is now, ``waiting`` for an answer, or ``needed``."""
        raise NotImplementedError

    def agreed(self, ctx: Any, p: Proposal) -> list[UUID]:
        """Who did."""
        raise NotImplementedError

    def drop(self, ctx: Any, p: Proposal) -> None:
        """It is no longer asked."""
        raise NotImplementedError


def store() -> Store:
    return registry.one("proposals.store")


def signoff(ctx: Any, p: Proposal) -> SignOff | None:
    """Who signs this one off; None where nobody has to."""
    return next((s for s in registry.active(SIGNOFF) if s.wanted(ctx, p)), None)


def now() -> datetime:
    return datetime.now(timezone.utc)


def as_uuid(value: Any, missing: str) -> UUID:
    try:
        return value if isinstance(value, UUID) else UUID(str(value))
    except ValueError:
        raise Refused(missing) from None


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
