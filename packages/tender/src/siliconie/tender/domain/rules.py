"""Tender's rules, free of storage."""
from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from . import entities as e
from .errors import Refused, Rejected

PRICE = "price"  # the price's key among the criteria
HUNDRED = Decimal("100")
REBID = timedelta(days=1)  # how long bidders get, at the least, when the bill changes


def text(value: Any, field: str, most: int, *, required: bool = False) -> str:
    found = str(value or "").strip()
    if required and not found:
        raise Rejected(field, "required")
    if len(found) > most:
        raise Rejected(field, "too_long")
    return found


def one_of(value: Any, field: str, choices: tuple[str, ...]) -> str:
    if value not in choices:
        raise Rejected(field, "invalid_tender_choice")
    return value


def percent(value: Any, field: str) -> Decimal:
    try:
        found = Decimal(str(value).strip())
    except InvalidOperation:
        raise Rejected(field, "invalid_tender_percent") from None
    if isinstance(value, bool) or not found.is_finite() or not 0 <= found <= HUNDRED or found != round(found, 2):
        raise Rejected(field, "invalid_tender_percent")
    return round(found, 2)


def whole(value: Any, field: str, least: int, most: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not least <= value <= most:
        raise Rejected(field, "out_of_range")
    return value


def money(value: Any, field: str) -> Decimal | None:
    """An amount above 0, in hundredths; None for none."""
    if value is None or value == "":
        return None
    try:
        found = Decimal(str(value).strip())
    except InvalidOperation:
        raise Rejected(field, "invalid_tender_amount") from None
    if isinstance(value, bool) or not found.is_finite() or not 0 < found <= e.MOST_TOTAL or found != round(found, 2):
        raise Rejected(field, "invalid_tender_amount")
    return round(found, 2)


def ids(value: Any, field: str, most: int) -> list[UUID]:
    try:
        found = list(dict.fromkeys(x if isinstance(x, UUID) else UUID(str(x)) for x in value))
    except (TypeError, ValueError):
        raise Rejected(field, "invalid_tender_list") from None
    if len(found) > most:
        raise Rejected(field, "too_many")
    return found


def moment(value: datetime | None, field: str) -> datetime | None:
    if value is not None and value.tzinfo is None:
        raise Rejected(field, "invalid_tender_time")
    return value


def scored(value: Any) -> list[dict[str, Any]]:
    """What people score: ``{"title", "weight", "guide", "max", "pass_mark"}`` each. Scoring checks the rest."""
    if not isinstance(value, list) or any(
            not isinstance(x, Mapping) or set(x) - {"title", "weight", "guide", "max", "pass_mark"} for x in value):
        raise Rejected("criteria", "invalid_tender_criterion")
    return [dict(x) for x in value]


def all_criteria(tender: e.Tender) -> list[dict[str, Any]]:
    """What people score, then the price, as scoring takes them."""
    price = [{"key": PRICE, "title": "Price", "kind": "lowest", "weight": str(tender.price_weight)}]
    return [*tender.criteria, *(price if tender.price_weight else [])]


def may_publish(tender: e.Tender, now: datetime) -> None:
    weights = sum((Decimal(str(c["weight"])) for c in tender.criteria), tender.price_weight)
    if weights != HUNDRED:
        raise Refused("tender_weights_not_100")
    if tender.closes_at is None or tender.closes_at <= now:
        raise Rejected("closes_at", "tender_time_past")
    if tender.questions_until is not None and tender.questions_until > tender.closes_at:
        raise Rejected("questions_until", "tender_questions_after_close")
    if tender.site_visit_at is not None:
        visit(tender.site_visit_at, tender.closes_at, now)


def visit(at: datetime, closes: datetime, now: datetime) -> None:
    """A visit to the site is still to come, and leaves time to bid."""
    if at <= now:
        raise Rejected("site_visit_at", "tender_time_past")
    if at >= closes:
        raise Rejected("site_visit_at", "tender_visit_after_close")


def security_given(tender: e.Tender, bid: e.Bid) -> None:
    """The security a tender asks for is there, and is enough."""
    if (tender.security or tender.security_amount) and not bid.security:
        raise Rejected("security", "required")
    if tender.security_amount and (bid.security_amount is None or bid.security_amount < tender.security_amount):
        raise Rejected("security_amount", "tender_security_too_small")


def takes_bids(tender: e.Tender, at: datetime) -> bool:
    return tender.status == e.OPEN and tender.closes_at is not None and at < tender.closes_at


def new_deadline(tender: e.Tender, given: datetime | None, at: datetime, *, new_bill: bool) -> datetime:
    """When it closes after an addendum: never sooner, and with time to price a changed bill."""
    assert tender.closes_at is not None
    if given is not None and given < tender.closes_at:
        raise Rejected("closes_at", "tender_deadline_sooner")
    closes = given or tender.closes_at
    if new_bill and closes < at + REBID:
        raise Rejected("closes_at", "tender_too_close")
    return closes


def choice_needs_reason(bid: e.Bid, bids: list[e.Bid]) -> bool:
    """Anything but the single best, among those that did not decline."""
    ranks = [b.rank for b in bids if b.status == e.SUBMITTED and b.rank is not None]
    return bid.rank != min(ranks) or ranks.count(bid.rank) > 1


# -- rates ----------------------------------------------------------------------------------------------------------
def carried(lines: list[dict[str, Any]], version: dict[str, Any]) -> list[dict[str, Any]]:
    """An offer's rates as the start of one on another version: those whose item is still there, at its quantity."""
    items = {x["id"] for x in version["lines"] if x["kind"] == "item" and not x["provisional"]}
    return [{"line": x["line"], "rate": x["rate"], "specs": x["specs"], "note": x["note"],
             "lead_days": x["lead_days"]} for x in lines if x["line"] in items]
