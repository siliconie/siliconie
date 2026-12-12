"""A person's digital goods, for the kernel's personal data requests. Items and stock are the place's records, not
the person's; erasing takes the person off the movements and price changes they recorded, and removes what they
were handed (keys handed out are never given to anyone else)."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from .ports import store


def export(ctx: Any, person: UUID) -> dict[str, Any]:
    s = store()
    return {"grants": [{"grant": g.id, "item": g.item_id, "place": g.container_id, "reference": g.reference,
                        "downloads": g.downloads, "revoked": g.revoked, "at": g.created_at}
                       for g in s.grants.all_of(person)]}


def erase(ctx: Any, person: UUID) -> int:

    s = store()
    return s.movements.forget(person) + s.prices.forget(person) + s.grants.forget(person)
