"""Paying commissions into affiliates' wallets, where wallet is installed."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from django.db import transaction

from siliconie.kernel import Context, plugin
from siliconie.wallet.interface import api as wallet

from ..application.ports import Wallets


@plugin("wallet", default=True)
class IntoWallets(Wallets):
    def pay(self, ctx: Context, person: UUID, currency: str, amount: Any, tag: str, description: str, *,
            from_fees: bool) -> None:
        with transaction.atomic():  # a refusal leaves nothing behind
            wallet.credit(ctx, person, currency, amount, tag, description, from_fees=from_fees)


PLUGINS = [IntoWallets]
LISTENERS: list[Any] = []
