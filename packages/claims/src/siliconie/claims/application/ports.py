"""Claims' ports: its store, the subjects other packages plug in, and small helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Contract, Invalid, Mode, NotFound, contract, registry, types

from ..domain.errors import Rejected
from ..domain.repositories import Claims

SUBJECT = "claims.subject"


@contract
class Store(Contract):
    """Where claims keeps its records. Infrastructure brings the Django store."""

    name = "claims.store"
    mode = Mode.ONE

    claims: Claims


@contract
class Subject(Contract):
    """Something another package owns that can be claimed for, such as a shipment: the package declares its type
    implements ``claims.subject``, plugs one of these in for that ``type``, and says who may claim and from whom.
    ``ctx`` is the claimant's: a person's, or staff acting in their place."""

    name = SUBJECT
    mode = Mode.ALL
    type: str = ""

    def against(self, subject_id: str) -> UUID | None:
        """The place that answers claims for it, or None when there is no such thing (or none answers yet)."""
        raise NotImplementedError

    def claimant(self, ctx: Any, subject_id: str) -> str | None:
        """Who may claim: ``"person"`` (the person themself), ``"place"`` (for ``ctx.container``), or None."""
        raise NotImplementedError

    def label(self, subject_id: str) -> str:
        """How people know it, such as a tracking code: kept on the claim and shown beside it."""
        return ""

    def worth(self, subject_id: str) -> tuple[Decimal, str] | None:
        """At most how much may be claimed, and in what currency; None for no limit."""
        return None


def store() -> Store:
    return registry.one("claims.store")


def subject_of(subject_type: Any) -> Subject:
    found = types.serving(SUBJECT, str(subject_type or ""))
    if found is None:
        raise NotFound(code="claims_subject_unknown")
    return found


def now() -> datetime:
    return datetime.now(timezone.utc)


def as_uuid(value: Any) -> UUID:
    return value if isinstance(value, UUID) else UUID(str(value))


@contextmanager
def refusals() -> Iterator[None]:
    """Turn the domain's refusals into the kernel's errors."""
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields={exc.field: exc.code}) from None
