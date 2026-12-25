"""Where inventory is installed, dispensing takes the medicines out of the pharmacy's stock."""
from __future__ import annotations

from typing import Any

from siliconie.inventory.interface import api as inventory
from siliconie.kernel import plugin

from ..application.ports import Stock


@plugin("inventory", default=True)
class FromInventory(Stock):
    def take(self, ctx: Any, reference: str, lines: list[dict]) -> None:
        inventory.commit(ctx, reference, lines)


PLUGINS = [FromInventory]
LISTENERS: list[Any] = []
