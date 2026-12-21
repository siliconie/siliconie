"""The wallet as a way of paying in payments: method ``wallet``, for the person the payment is from."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import plugin
from siliconie.payments.interface import api as payments
from siliconie.payments.interface.providers import Declined, Provider, Started

from ..application import wallets
from ..domain.errors import Refused


@plugin("wallet", default=True)
class WalletProvider(Provider):
    label = "Wallet"
    methods = ("wallet",)
    refunds = True
    escrow = True

    def ready(self, ctx: Any) -> bool:
        return payments.in_custody(ctx.container.id)

    def collect(self, ctx: Any, charge: Any) -> Started:
        try:
            name = wallets.pay(ctx, UUID(charge.id), charge.person, charge.currency, charge.amount,
                               charge.description)
        except Refused as exc:
            raise Declined(exc.code) from None
        return Started(provider_ref=name, status="succeeded")

    def refund(self, ctx: Any, refund: Any) -> Started:
        wallets.give_back(ctx, UUID(refund.id), UUID(refund.charge_id), refund.amount, refund.description)
        return Started(provider_ref=f"refund:{refund.id}", status="succeeded")
