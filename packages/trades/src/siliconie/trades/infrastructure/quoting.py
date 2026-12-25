"""Where quotes is installed: an accepted quote can be carried on as a trade."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import plugin
from siliconie.quotes.interface import api as quotes

from ..application.ports import Offers


@plugin("quotes", default=True)
class Quotes(Offers):
    key = "quotes.quote"

    def describe(self, place: UUID, key: UUID) -> dict[str, Any] | None:
        return quotes.quote(place, key)


PLUGINS = [Quotes]
LISTENERS: list[Any] = []
