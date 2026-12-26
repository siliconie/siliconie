"""Where billing is installed, the patient's share of a visit is invoiced through it."""
from __future__ import annotations

from typing import Any

from siliconie.billing.interface import api as billing
from siliconie.kernel import plugin

from ..application.ports import Billing


@plugin("billing", default=True)
class FromBilling(Billing):
    def bill(self, ctx: Any, given: dict[str, Any]) -> dict[str, Any]:
        made = billing.bill(ctx, given)
        return {"id": made["id"], "token": made["token"]}


PLUGINS = [FromBilling]
LISTENERS: list[Any] = []
