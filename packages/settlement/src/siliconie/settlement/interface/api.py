"""What other packages may use of settlement.

    from siliconie.settlement.interface import api as settlement

    settlement.owe(carrier, shop, "25000", "TZS", "logistics.cash_on_delivery",
                   source_type="logistics.shipment", source_id=s.id)      # once per kind and source
    settlement.withdraw("logistics.shipment", s.id)                       # called off, not paid out yet
    settlement.balances(shop)   # [{"place", "currency", "owed": Decimal, "entries"}]
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from ..application import ledger
from . import shapes


def owe(payer: UUID, payee: UUID, amount: Any, currency: str, kind: str, *, source_type: str = "",
        source_id: Any = "", memo: str = "") -> dict[str, Any] | None:
    """Record that one place owes another. ``kind`` starts with your package's name. None when already recorded
    for the kind and source, or when a place would owe itself."""
    found = ledger.owe(payer, payee, amount, currency, kind, source_type=source_type, source_id=source_id,
                       memo=memo)
    return shapes.entry(found) if found else None


def withdraw(source_type: str, source_id: Any, kind: str = "") -> int:
    return ledger.withdraw(source_type, source_id, kind)


def balances(place: UUID) -> list[dict[str, Any]]:
    return ledger.balances(place)
