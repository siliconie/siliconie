"""Pipelines' rules, apart from any storage."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from . import entities as e
from .errors import Refused, Rejected

MOST_STAGES = 20
_CURRENCY = re.compile(r"^[A-Z]{3}$")


def text(value: Any, field: str, most: int, *, needed: bool = False) -> str:
    found = " ".join(str(value or "").split())
    if needed and not found:
        raise Rejected(field, "required")
    if len(found) > most:
        raise Rejected(field, "too_long")
    return found


def currency(value: Any) -> str:
    found = str(value or "").strip().upper()
    if found and not _CURRENCY.match(found):
        raise Rejected("currency", "invalid_currency")
    return found


def kind(value: Any) -> str:
    if value not in e.KINDS:
        raise Rejected("kind", "invalid_stage_kind")
    return value


def odds(value: Any, field: str = "odds") -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 100:
        raise Rejected(field, "invalid_odds")
    return value


def days(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 3650:
        raise Rejected("stale_days", "out_of_range")
    return value


def amount(value: Any) -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        found = Decimal(str(value))
    except InvalidOperation:
        raise Rejected("amount", "invalid_card_amount") from None
    if not found.is_finite() or found < 0 or found >= Decimal("1e15") or found != found.quantize(Decimal("0.01")):
        raise Rejected("amount", "invalid_card_amount")
    return found


def day(value: Any) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise Rejected("close_on", "invalid_date") from None


def one_stage(raw: Any, field: str = "stages") -> tuple[str, str, int, int | None]:
    """(name, kind, odds, stale days) of a stage. Won stages have odds 100 and lost 0 unless said."""
    raw = raw if isinstance(raw, dict) else {"name": raw}
    name = text(raw.get("name"), field, 60, needed=True)
    k = kind(raw.get("kind") or e.OPEN)
    given = odds(raw.get("odds"), field)
    return name, k, given if given is not None else 100 if k == e.WON else 0, days(raw.get("stale_days"))


def stages(given: list[Any]) -> list[tuple[str, str, int, int | None]]:
    """Each stage, checked: at least one open, names once."""
    if not given:
        raise Rejected("stages", "required")
    if len(given) > MOST_STAGES:
        raise Rejected("stages", "too_many")
    out = [one_stage(raw) for raw in given]
    names = [name.lower() for name, _, _, _ in out]
    if len(set(names)) != len(names):
        raise Rejected("stages", "stage_names_repeat")
    if not any(k == e.OPEN for _, k, _, _ in out):
        raise Rejected("stages", "needs_an_open_stage")
    return out


def odds_of(card: e.Card, stage: e.Stage) -> int:
    if card.status == e.WON:
        return 100
    if card.status == e.LOST:
        return 0
    return card.odds if card.odds is not None else stage.odds


def weighted(card: e.Card, stage: e.Stage) -> Decimal:
    return ((card.amount or Decimal(0)) * odds_of(card, stage) / 100).quantize(Decimal("0.01"))


def stale(card: e.Card, stage: e.Stage, at: datetime) -> bool:
    return card.status == e.OPEN and stage.stale_days is not None and card.entered_at is not None and \
        card.entered_at + timedelta(days=stage.stale_days) < at


def may_change(card: e.Card) -> None:
    if card.went_to_id is not None:
        raise Refused("card_promoted")


def rank_between(before: float | None, after: float | None) -> float:
    """A rank between two neighbours; None for none on that side."""
    if before is None and after is None:
        return 0.0
    if before is None:
        return after - 1.0
    if after is None:
        return before + 1.0
    return (before + after) / 2
