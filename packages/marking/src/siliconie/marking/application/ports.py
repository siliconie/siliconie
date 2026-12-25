"""Marking's ports: its store, the readers that read scanned scripts, and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Forbidden, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Candidates, Exams, Scripts


@contract
class Store(Contract):
    """Where marking keeps its records. Infrastructure brings the Django store."""

    name = "marking.store"
    mode = Mode.ONE

    exams: Exams
    candidates: Candidates
    scripts: Scripts


@contract
class Reader(Contract):
    """Reads a scanned script: plugged in by a package that can (an OCR service, an AI vision model). It only reads;
    it never decides a mark is right. Whatever it isn't sure of goes to the review queue."""

    name = "marking.reader"
    mode = Mode.ALL
    key: str = ""
    label: Any = ""

    def read(self, ctx: Any, exam: dict[str, Any], file: str) -> dict[str, Any]:
        """{"exam_number", "exam_number_confidence", "total", "total_confidence",
        "marks": [{"no", "mark", "confidence"}]}: anything it couldn't read is left out or None."""
        raise NotImplementedError


@contract
class Destination(Contract):
    """Where final marks can be sent, plugged in by the package that keeps marks (gradebook: an assessment)."""

    name = "marking.destination"
    mode = Mode.ALL
    key: str = ""
    label: Any = ""

    def describe(self, place: UUID, key: UUID) -> dict[str, Any] | None:
        """{"label", "out_of", "students": [{"id", "number", "name"}]}, or None if the place has no such thing."""
        raise NotImplementedError

    def send(self, ctx: Any, key: UUID, rows: list[dict[str, Any]]) -> None:
        """Set these marks: [{"student", "marks", "absent"}]. Refusing stops the sending."""
        raise NotImplementedError


def destination(key: str) -> Destination | None:
    for found in registry.active("marking.destination"):
        if found.key == key:
            return found
    return None


def store() -> Store:
    return registry.one("marking.store")


def reader(key: str) -> Reader | None:
    for found in registry.active("marking.reader"):
        if found.key == key:
            return found
    return None


def readers() -> list[Reader]:
    return list(registry.active("marking.reader"))


def now() -> datetime:
    return datetime.now(timezone.utc)


def as_uuid(value: Any, field: str) -> UUID | None:
    if value in (None, ""):
        return None
    if isinstance(value, UUID):
        return value
    try:
        return UUID(str(value))
    except ValueError:
        raise Rejected(field, "invalid") from None


@contextmanager
def refusals() -> Iterator[None]:
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields={exc.field: exc.code}) from None
    except Refused as exc:
        if exc.code.startswith("no_such_"):
            raise NotFound(code=exc.code) from None
        if exc.code.startswith("not_your_"):
            raise Forbidden(code=exc.code) from None
        raise Conflict(code=exc.code) from None
