"""Exchange rates."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

PLATFORM, PLACE = "platform", "place"
# How many digits after the point each currency uses; two for any not listed.
EXPONENTS = {"TZS": 2, "KES": 2, "UGX": 0, "RWF": 0, "BIF": 0, "JPY": 0, "KRW": 0, "XOF": 0, "XAF": 0,
             "BHD": 3, "KWD": 3, "OMR": 3, "JOD": 3, "TND": 3}


@dataclass
class Rate:
    """One unit of ``base`` is worth ``rate`` units of ``quote``, from ``effective_at`` on."""

    id: UUID
    container_id: UUID | None  # None: the platform's rate
    base: str
    quote: str
    rate: Decimal
    effective_at: datetime
    source: str = "manual"
    note: str = ""
    recorded_by: UUID | None = None
    created_at: datetime | None = None
