"""Where remittances is installed: a rule can read a place's gifts to funds of a category (tithe, offering...)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext_lazy as _

from siliconie.kernel import plugin
from siliconie.remittances.interface.bases import Basis

from ..application.ports import store
from ..domain import entities as e


@plugin("giving", default=True)
class FundCategories(Basis):
    key = "giving.category"
    label = _("Gifts to funds of a category")

    def values(self) -> list[dict[str, Any]]:
        return [{"value": c, "name": c.replace("_", " ").capitalize()} for c in e.CATEGORIES]

    def income(self, ctx: Any, value: str, start: date, end: date) -> Decimal:
        funds = {f.id for f in store().funds.of(ctx.container.id) if f.category == value}
        return sum((g.amount for g in store().gifts.of(ctx.container.id, since=start, until=end, status=e.RECORDED)
                    if g.fund_id in funds), Decimal("0.00"))


PLUGINS = [FundCategories]
LISTENERS: list[Any] = []
