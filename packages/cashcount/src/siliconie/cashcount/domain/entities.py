"""Cash counts: money collected in cash (an offering, a shop's takings, a gate's tickets) is counted onto a sheet,
one line for each fund or purpose it is for, with the notes and coins counted. The counter submits it; then enough
other people sign it off, and only then does it post: each line goes to where it belongs, such as a gift to a
giving fund. Anyone signing may send it back with a reason, and it goes back to its counter as a draft."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

DRAFT, SUBMITTED, SIGNED_OFF, VOIDED = "draft", "submitted", "signed_off", "voided"
METHODS = ("cash", "cheque", "mobile_money", "other")
MOST_LINES = 60
MOST_SIGNOFFS = 3
DENOMINATIONS = ("10000", "5000", "2000", "1000", "500", "200", "100", "50")  # Tanzanian shillings


@dataclass
class Sheet:
    id: UUID
    container_id: UUID
    number: str
    title: str
    counted_on: date
    currency: str = "TZS"
    required_signoffs: int = 2
    status: str = DRAFT
    note: str = ""
    prepared_by: UUID | None = None
    submitted_at: datetime | None = None
    signed_off_at: datetime | None = None
    returned_reason: str = ""
    void_reason: str = ""
    voided_by: UUID | None = None
    created_at: datetime | None = None


@dataclass
class Line:
    id: UUID
    sheet_id: UUID
    label: str
    amount: Decimal
    method: str = "cash"
    target: str = ""  # where it posts, such as giving.fund
    target_id: str = ""  # which one, such as the fund's id
    denominations: dict[str, int] = field(default_factory=dict)  # note or coin value -> how many
    note: str = ""
    position: int = 0


@dataclass
class Signoff:
    id: UUID
    sheet_id: UUID
    person_id: UUID
    signed_at: datetime
    note: str = ""
