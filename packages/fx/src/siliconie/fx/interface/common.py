"""Inputs shared by the places' and the platform's operations."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from siliconie.kernel import Page


@dataclass
class Filter(Page):
    base: str = ""
    quote: str = ""


@dataclass
class Record:
    base: str
    quote: str
    rate: Decimal  # one unit of base is worth this many of quote
    effective_at: datetime | None = None  # from when; now if not given
    note: str = ""


@dataclass
class One:
    id: UUID


@dataclass
class Convert:
    amount: Decimal
    base: str  # from
    quote: str  # to
    at: datetime | None = None  # the rate in force then; now if not given
