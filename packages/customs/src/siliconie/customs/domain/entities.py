"""What customs keeps. A clearing agent (a place) keeps a tariff: per HS code prefix, the import duty, excise and
VAT rates it works with. A declaration is goods it clears for a client (another place, or itself): lines with
their HS codes, origin and value, plus freight and insurance. Duties follow from the tariff; customs gives an
entry number when it assesses them, and the goods are cleared once they are paid."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

ZERO = Decimal("0")
IMPORT, EXPORT = "import", "export"
DRAFT, SUBMITTED, ASSESSED, CLEARED, HELD, WITHDRAWN = (
    "draft", "submitted", "assessed", "cleared", "held", "withdrawn")
EDITABLE = (DRAFT,)


@dataclass
class Rate:
    id: UUID
    container_id: UUID
    hs_prefix: str  # digits only, 2 to 10
    duty: Decimal = ZERO  # percent
    excise: Decimal = ZERO
    vat: Decimal = ZERO
    label: str = ""


@dataclass
class Declaration:
    id: UUID
    container_id: UUID  # the clearing agent
    client_id: UUID
    direction: str
    reference: str
    currency: str = "TZS"
    lines: list[dict[str, Any]] = field(default_factory=list)  # hs_code, description, origin, quantity, value
    freight: Decimal = ZERO
    insurance: Decimal = ZERO
    fee: Decimal = ZERO  # the agent's fee
    duties: dict[str, str] = field(default_factory=dict)  # customs_value, duty, excise, vat, total
    subject_type: str = ""  # what it clears, such as freight.booking
    subject_id: str = ""
    status: str = DRAFT
    entry_number: str = ""
    steps: list[dict[str, Any]] = field(default_factory=list)
    note: str = ""
    created_at: datetime | None = None
