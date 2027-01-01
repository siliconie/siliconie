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
        """``exam`` may say how its numbers look ("number_looks"). {"exam_number", "exam_number_confidence", "total", "total_confidence",
        "marks": [{"no", "mark", "confidence"}]}: anything it couldn't read is left out or None."""
        raise NotImplementedError


@contract
class Marker(Contract):
    """Marks written answers against the exam's questions, plugged in by a package that can (an AI vision model). It
    only proposes: no mark counts until a person approves it."""

    name = "marking.marker"
    mode = Mode.ALL
    key: str = ""
    label: Any = ""

    def mark(self, ctx: Any, exam: dict[str, Any], files: list[str]) -> list[dict[str, Any]]:
        """[{"no", "mark", "answer", "why", "confidence"}] from a script's pages, in order."""
        raise NotImplementedError

    def scheme(self, ctx: Any, questions: list[dict[str, Any]], files: list[str], text: str) -> dict[str, Any]:
        """A marking scheme read from pictures or text: {"instructions", "questions": [{"no", "most", "question",
        "answer", "guidance", "criteria": [{"text", "marks"}]}]}. Nothing it gives is kept until a person saves it."""
        raise NotImplementedError


@contract
class Opener(Contract):
    """Opens a file a scheme is in, where storage is installed."""

    name = "marking.opener"
    mode = Mode.ALL

    def open(self, ctx: Any, file: str) -> tuple[str, list[list[list[str]]]]:
        """Its text, and its tables as rows of cells."""
        raise NotImplementedError


def opener() -> Opener | None:
    return next(iter(registry.active("marking.opener")), None)


@contract
class Allowance(Contract):
    """Counts scripts read or marked by a reader, plugged in by whoever sells them (such as a plan's limit)."""

    name = "marking.allowance"
    mode = Mode.ALL

    def check(self, ctx: Any) -> None:
        """Before paying for a reading: raise the kernel's Conflict when there is none left."""

    def take(self, ctx: Any) -> None:
        """One was read: count it, in the same transaction."""


def marker(key: str) -> Marker | None:
    return next((x for x in registry.active("marking.marker") if x.key == key), None)


def markers() -> list[Marker]:
    return list(registry.active("marking.marker"))


@contextmanager
def counted(ctx: Any) -> Iterator[None]:
    """One reading, counted only when it worked."""
    for x in registry.active("marking.allowance"):
        x.check(ctx)
    yield
    for x in registry.active("marking.allowance"):
        x.take(ctx)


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
