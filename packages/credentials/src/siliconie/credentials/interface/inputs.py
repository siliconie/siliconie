"""Inputs staff and people share. Days are written as 2027-01-31; empty text clears one."""
from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Any
from uuid import UUID

from ..application.records import DETAILS


@dataclass
class One:
    id: UUID


@dataclass
class WithReason:
    id: UUID
    reason: str


@dataclass
class ShareWith:
    id: UUID
    to: UUID  # the other place


@dataclass
class Upload:
    name: str
    content_type: str
    size: int


@dataclass
class RecordDetails:
    title: str = ""  # its kind's unless said
    issuer: str = ""
    number: str = ""
    starts_on: str = ""
    expires_on: str = ""  # the last day it holds
    file: str = ""  # a file uploaded for it
    note: str = ""  # only for those who keep it


@dataclass
class RecordChanges:
    id: UUID
    title: str | None = None
    issuer: str | None = None
    number: str | None = None
    starts_on: str | None = None
    expires_on: str | None = None
    file: str | None = None
    note: str | None = None


def given(data: Any) -> dict[str, Any]:
    return {k: v for k in DETAILS if (v := getattr(data, k, None)) not in (None, "")}


def changed(data: Any) -> dict[str, Any]:
    """What was said; the rest stays."""
    return {f.name: v for f in fields(data) if f.name != "id" and (v := getattr(data, f.name)) is not None}
