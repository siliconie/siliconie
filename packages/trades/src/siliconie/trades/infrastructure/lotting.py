"""Where lots is installed: a trade can be for goods from a lot, and dispatching takes them out of it as "sold"."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, on, plugin
from siliconie.lots.interface import api as lots

from ..application import dealing
from ..application.ports import Goods
from ..domain.errors import Refused


@plugin("lots", default=True)
class Lots(Goods):
    key = "lots.lot"

    def describe(self, place: UUID, key: UUID) -> dict[str, Any] | None:
        found = lots.lot(place, key)
        if found is None:
            return None
        return {"label": f"{found['product']} ({found['code']})", "quantity": found["quantity"],
                "unit": found["unit"], "active": found["status"] == "active"}

    def dispatched(self, ctx: Any, key: UUID, quantity: Decimal, reference: str, details: dict[str, str]) -> None:
        try:
            lots.take(ctx, key, "sold", quantity, {"trade": reference, **dict(list(details.items())[:20])})
        except lots.Unavailable:
            raise Refused("trade_goods_unavailable") from None


@on("lots.recalled")
def recalled(ctx: Context, event: Any) -> None:
    dealing.lot_recalled(ctx, event.container, list(event.lots), event.code, event.reason)


PLUGINS = [Lots]
LISTENERS = [recalled]
