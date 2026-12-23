"""Rules about events, free of storage."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

from . import entities as e
from .errors import Refused, Rejected


def text(value: Any, field: str, most: int, *, needed: bool = False) -> str:
    out = str(value or "").strip()
    if needed and not out:
        raise Rejected(field, "required")
    if len(out) > most:
        raise Rejected(field, "too_long")
    return out


def when(value: Any, field: str) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        found = value
    else:
        try:
            found = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            raise Rejected(field, "invalid") from None
    return found if found.tzinfo else found.replace(tzinfo=timezone.utc)


def count(value: Any, field: str, *, low: int = 1, high: int = 1_000_000) -> int | None:
    if value in (None, ""):
        return None
    try:
        out = int(value)
    except (TypeError, ValueError):
        raise Rejected(field, "invalid") from None
    if not low <= out <= high:
        raise Rejected(field, "out_of_range")
    return out


def money(value: Any) -> Decimal:
    try:
        out = Decimal(str(value if value not in (None, "") else "0")).quantize(Decimal("0.01"))
    except InvalidOperation:
        raise Rejected("price", "invalid") from None
    if out < 0 or out > Decimal("1000000000"):
        raise Rejected("price", "out_of_range")
    return out


def url(value: Any) -> str:
    out = text(value, "online_url", 500)
    if out and not out.startswith(("https://", "http://")):
        raise Rejected("online_url", "invalid_url")
    return out


def ready(ev: e.Event, tickets: list[e.TicketType]) -> None:
    """An event ready to publish."""
    if ev.starts_at is None:
        raise Rejected("starts_at", "required")
    if ev.ends_at is not None and ev.ends_at < ev.starts_at:
        raise Rejected("ends_at", "ends_before_it_starts")
    if not ev.venue and not ev.online_url:
        raise Rejected("venue", "say_where")
    if not tickets:
        raise Rejected("tickets", "add_a_ticket")


def on_sale(ev: e.Event, t: e.TicketType, at: datetime) -> None:
    if ev.status != e.PUBLISHED:
        raise Refused("event_not_open")
    if (ev.ends_at or ev.starts_at) is not None and at > (ev.ends_at or ev.starts_at):
        raise Refused("event_over")
    if not t.on_sale or (t.sales_start and at < t.sales_start) or (t.sales_end and at > t.sales_end):
        raise Refused("ticket_not_on_sale")
