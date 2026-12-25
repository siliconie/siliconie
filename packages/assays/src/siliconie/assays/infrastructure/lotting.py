"""Where lots is installed: an assay can be about a lot, and goes into the lot's history as "tested"."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from django.utils.translation import gettext_lazy as _

from siliconie.kernel import plugin
from siliconie.lots.interface import api as lots

from ..application.ports import Subject


@plugin("lots", default=True)
class Lots(Subject):
    key = "lots.lot"
    label = _("Lot")

    def describe(self, place: UUID, key: UUID) -> str | None:
        found = lots.lot(place, key)
        return f"{found['product']} ({found['code']})" if found else None

    def recorded(self, ctx: Any, key: UUID, assay: dict[str, Any]) -> None:
        data = {"assay": assay["id"], "source": assay["source"]}
        if assay["lab"]:
            data["lab"] = assay["lab"]
        for r in assay["results"][:30]:
            data[r["name"]] = f"{r['value']} {r['unit']}".strip()
        try:
            lots.record(ctx, key, "tested", data)
        except lots.Unavailable:  # used up or recalled: the assay stands, the lot's history is closed
            pass


PLUGINS = [Lots]
LISTENERS: list[Any] = []
