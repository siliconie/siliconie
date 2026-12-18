"""What other packages may use of affiliates.

    from siliconie.affiliates.interface import api as affiliates

    affiliates.owed(affiliate_id)   # [{"currency", "pending", "owed", "paid"}]
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from ..application import commissions


def owed(affiliate_id: UUID) -> list[dict[str, Any]]:
    return commissions.totals(affiliate_id)
