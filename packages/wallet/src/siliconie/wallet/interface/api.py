"""For other packages: paying money into a person's wallet.

    from siliconie.wallet.interface import api as wallet

    wallet.credit(ctx, person, "TZS", "1500.00", tag, "Commission from Duka")  # out of the place's balance
    wallet.credit(ctx, person, "TZS", "1500.00", tag, "Referral reward", from_fees=True)  # out of the platform's fees
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from ..application import wallets
from ..application.ports import refusals


def credit(ctx: Context, person: UUID, currency: str, amount: Any, tag: str, description: str, *,
           from_fees: bool = False) -> dict[str, Any]:
    """Raises Conflict (``wallet_not_ready``, ``wallet_recipient_frozen``, ``wallet_recipient_over_limit``) and
    Invalid (payments' ``insufficient_balance``) when the source has too little."""
    with refusals():
        m = wallets.credit(ctx, person, currency, amount, tag, description, from_fees=from_fees)
    return {"movement": m.id, "wallet": m.wallet_id, "amount": str(m.amount), "balance": str(m.balance)}
