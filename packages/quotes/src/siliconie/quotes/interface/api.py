"""For packages that carry an accepted quote on (trades):

    from siliconie.quotes.interface import api as quotes

    quotes.quote(place, id)   # a quote with its lines, money and invoices, or none
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from ..application.ports import store
from . import shapes


def quote(place: UUID, key: UUID) -> dict[str, Any] | None:
    x = store().quotes.get(key)
    if x is None or x.container_id != place:
        return None
    return shapes.quote(x)
