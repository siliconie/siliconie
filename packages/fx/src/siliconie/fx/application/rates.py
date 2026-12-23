"""Recording rates and converting with them."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Recorded
from .ports import as_uuid, now, store


def record(ctx: Context, place: UUID | None, given: dict[str, Any]) -> e.Rate:
    base, quote = rules.currency(given.get("base"), "base"), rules.currency(given.get("quote"), "quote")
    if base == quote:
        raise Rejected("quote", "same_currency")
    at = given.get("effective_at") or now()
    if isinstance(at, datetime) and at.tzinfo is None:
        at = at.replace(tzinfo=timezone.utc)
    r = e.Rate(id=new_id(), container_id=place, base=base, quote=quote, rate=rules.rate(given.get("rate")),
               effective_at=at, source=str(given.get("source") or "manual")[:40],
               note=str(given.get("note") or "")[:500], recorded_by=ctx.actor.id, created_at=now())
    store().rates.add(r)
    ctx.emit(Recorded(rate=r.id, container=place, base=base, quote=quote))
    ctx.changed("fx.rate", resource=r.id)
    return r


def remove(ctx: Context, place: UUID | None, key: Any) -> None:
    r = store().rates.get(as_uuid(key, "no_such_rate"))
    if r is None or r.container_id != place:
        raise Refused("no_such_rate")
    store().rates.delete(r.id)
    ctx.changed("fx.rate", resource=r.id)


def in_force(place: UUID | None, base: str, quote: str, at: datetime | None = None) -> tuple[e.Rate, Decimal, bool] | None:
    """The rate to use, with its value and whether it is the inverse of a recorded one. A place's own rates win."""
    at = at or now()
    rates = store().rates
    for scope in ([place, None] if place else [None]):
        found = rates.latest(scope, base, quote, at)
        if found:
            return found, found.rate, False
        back = rates.latest(scope, quote, base, at)
        if back:
            return back, Decimal(1) / back.rate, True
    return None


def convert(place: UUID | None, amount: Any, base: Any, quote: Any, at: datetime | None = None) -> dict[str, Any]:
    src, dst = rules.currency(base, "from"), rules.currency(quote, "to")
    value = rules.amount(amount)
    if src == dst:
        return {"amount": rules.rounded(value, dst), "currency": dst, "original": value, "original_currency": src,
                "rate": Decimal(1), "inverted": False, "rate_id": None, "effective_at": None, "source": "same"}
    got = in_force(place, src, dst, at)
    if got is None:
        raise Refused("no_rate")
    row, used, inverted = got
    return {"amount": rules.rounded(value * used, dst), "currency": dst, "original": value,
            "original_currency": src, "rate": used, "inverted": inverted, "rate_id": row.id,
            "effective_at": row.effective_at, "source": row.source,
            "scope": e.PLACE if row.container_id else e.PLATFORM}
