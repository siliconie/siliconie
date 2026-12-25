"""Where cash count is installed: a counted line can go to a giving fund, and posts as an anonymous gift."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext_lazy as _

from siliconie.cashcount.interface.destinations import Destination
from siliconie.kernel import plugin

from ..application import gifts
from ..application.ports import store
from ..domain import entities as e


@plugin("giving", default=True)
class GivingFunds(Destination):
    key = "giving.fund"
    label = _("Giving fund")

    def options(self, ctx: Any) -> list[dict[str, Any]]:
        return [{"id": str(f.id), "name": f.name} for f in store().funds.of(ctx.container.id)
                if f.status == e.ACTIVE]

    def post(self, ctx: Any, sheet: dict[str, Any], lines: list[dict[str, Any]]) -> None:
        gifts.post_count(ctx, sheet, lines)

    def unpost(self, ctx: Any, sheet: dict[str, Any]) -> None:
        gifts.unpost_count(ctx, sheet)


PLUGINS = [GivingFunds]
LISTENERS: list[Any] = []
