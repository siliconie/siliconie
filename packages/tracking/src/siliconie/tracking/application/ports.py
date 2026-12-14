"""Tracking's ports: its store, the plug-in a trackable thing's package writes, and small helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Contract, Invalid, Mode, NotFound, contract, registry, types

from ..domain.errors import Rejected
from ..domain.repositories import Milestones, Positions

SUBJECT = "tracking.subject"


@contract
class Store(Contract):
    """Where tracking keeps its records. Infrastructure brings the Django store."""

    name = "tracking.store"
    mode = Mode.ONE

    milestones: Milestones
    positions: Positions


@contract
class Subject(Contract):
    """Something another package owns that can be tracked, such as a shipment: the package declares its type
    implements ``tracking.subject``, plugs one of these in for that ``type``, and says who may follow it and who
    may say where it is. ``ctx`` is the asking person's."""

    name = SUBJECT
    mode = Mode.ALL
    type: str = ""

    def place(self, subject_id: str) -> UUID | None:
        """The place it belongs to, or None when there is no such thing."""
        raise NotImplementedError

    def can_follow(self, ctx: Any, subject_id: str) -> bool:
        """May they see its milestones and where it is?"""
        raise NotImplementedError

    def can_report(self, ctx: Any, subject_id: str) -> bool:
        """May they say where it is (the driver carrying it, say)?"""
        return False

    def live(self, subject_id: str) -> bool:
        """Is it moving now, so that positions are taken? Positions are refused otherwise."""
        return True


def store() -> Store:
    return registry.one("tracking.store")


def subject_of(subject_type: Any) -> Subject:
    found = types.serving(SUBJECT, str(subject_type or ""))
    if found is None:
        raise NotFound(code="tracking_subject_unknown")
    return found


def now() -> datetime:
    return datetime.now(timezone.utc)


@contextmanager
def refusals() -> Iterator[None]:
    """Turn the domain's refusals into the kernel's errors."""
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields={exc.field: exc.code}) from None
