"""Approvals' ports: its store, the subjects other packages plug in, and small helpers the use cases share."""
from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Invalid, Mode, NotFound, contract, registry, types

from ..domain.entities import Request
from ..domain.errors import Refused, Rejected
from ..domain.repositories import Decisions, Flows, Requests

SUBJECT = "approvals.subject"


@contract
class Store(Contract):
    """Where approvals keeps its records. Infrastructure brings the Django store."""

    name = "approvals.store"
    mode = Mode.ONE

    flows: Flows
    requests: Requests
    decisions: Decisions


@dataclass(frozen=True)
class About:
    """What is to be approved, as it stands now."""

    title: str
    fingerprint: str  # changes when anything that matters does; see ``fingerprint``
    amount: Decimal | None = None
    currency: str = ""
    involved: tuple[UUID, ...] = ()  # people who worked on it, beside whoever asks: they cannot decide


@contract
class Subject(Contract):
    """A kind of thing that can need approval. The package that owns the type declares that it implements
    ``approvals.subject`` and plugs one of these in for it. ``ctx`` is in the place the thing belongs to."""

    name = SUBJECT
    mode = Mode.ALL
    type: str = ""
    label: Any = ""  # what people call them, in the plural: "Tender awards"

    def describe(self, ctx: Any, subject_id: str) -> About | None:
        """The thing as it stands, or None when there is no such thing in ``ctx.container``. Read again before
        every approval: lock the record here if it may change meanwhile."""
        raise NotImplementedError

    def approved(self, ctx: Any, subject_id: str, request: Request) -> None:
        """Every step agreed. This runs in the decision's transaction: an error undoes the decision. ``ctx`` is the
        last approver's, who need not hold this package's permissions."""

    def rejected(self, ctx: Any, subject_id: str, request: Request) -> None:
        """Somebody refused."""

    def link(self, ctx: Any, subject_id: str) -> str:
        """Where it is seen, for notifications."""
        return ""


def fingerprint(*values: Any) -> str:
    """A short text that changes when any of the values does. Give amounts as they are kept, such as Decimals from
    the database, so 5 and 5.00 do not look like a change."""
    return hashlib.sha256(json.dumps([str(v) for v in values]).encode()).hexdigest()


def store() -> Store:
    return registry.one("approvals.store")


def subject_of(subject_type: Any) -> Subject:
    found = types.serving(SUBJECT, str(subject_type or ""))
    if found is None:
        raise Refused("no_such_approval_kind")
    return found


def now() -> datetime:
    return datetime.now(timezone.utc)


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
