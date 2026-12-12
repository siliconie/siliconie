"""PayLink's plug-in for form's pay questions."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.form.interface.api import Collector
from siliconie.kernel import plugin

from ..application import forms


@plugin("paylink", default=True)
class PayQuestions(Collector):
    def collect(self, ctx: Any, *, response: UUID, amount: str, currency: str, method: str, account: str,
                network: str, payer: dict[str, str], return_url: str, description: str) -> dict[str, Any]:
        return forms.collect(ctx, response=response, amount=amount, currency=currency, method=method,
                             account=account, network=network, payer=payer, return_url=return_url,
                             description=description)

    def ask_others(self, ctx: Any, *, response: UUID, amount: str, currency: str, title: str, message: str
                   ) -> dict[str, Any]:
        return forms.ask_others(ctx, response=response, amount=amount, currency=currency, title=title,
                                message=message)

    def methods(self, ctx: Any) -> set[str]:
        return forms.methods(ctx)
