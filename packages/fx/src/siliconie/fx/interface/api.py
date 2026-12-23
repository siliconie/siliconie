"""For other packages: rates and conversion.

    from siliconie.fx.interface import api as fx

    fx.rate(place, "USD", "TZS")                    # Decimal, or None when no rate is known
    fx.convert(place, Decimal("100"), "USD", "TZS")  # {"amount", "currency", "rate", "inverted", ...}; NotFound if none
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from ..application import rates
from ..application.ports import refusals


def rate(place: UUID | None, base: str, quote: str, at: datetime | None = None) -> Decimal | None:
    if base == quote:
        return Decimal(1)
    got = rates.in_force(place, base.upper(), quote.upper(), at)
    return got[1] if got else None


def convert(place: UUID | None, amount: Any, base: str, quote: str, at: datetime | None = None) -> dict[str, Any]:
    with refusals():
        return rates.convert(place, amount, base, quote, at)
