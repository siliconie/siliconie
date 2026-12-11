"""PayLink's rules, free of Django: what a link may say and ask for, whether it can be paid now, how much a
payment through it is, and its slug."""
from __future__ import annotations

import re
import secrets
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from .entities import AMOUNT_TYPES, FIXED, Link
from .errors import Rejected

TITLE_MAX, DESCRIPTION_MAX = 120, 2000
SLUG_LENGTH = 10
_SLUG_LETTERS = "abcdefghjkmnpqrstuvwxyz23456789"  # no 0, 1, i, l or o: read aloud, they get mixed up
_CURRENCY = re.compile(r"^[A-Z]{3}$")


def slug() -> str:
    return "".join(secrets.choice(_SLUG_LETTERS) for _ in range(SLUG_LENGTH))


def title(value: str) -> str:
    text = " ".join((value or "").split())
    if not text:
        raise Rejected("title", "required")
    if len(text) > TITLE_MAX:
        raise Rejected("title", "too_long")
    return text


def description(value: str) -> str:
    text = (value or "").strip()
    if len(text) > DESCRIPTION_MAX:
        raise Rejected("description", "too_long")
    return text


def money(value: Any, field: str) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        found = Decimal(str(value))
    except InvalidOperation:
        raise Rejected(field, "invalid_amount") from None
    if not found.is_finite() or found <= 0 or found.as_tuple().exponent < -2:
        raise Rejected(field, "invalid_amount")
    return found.quantize(Decimal("0.01"))


def currency(value: str) -> str:
    text = (value or "").strip().upper()
    if not _CURRENCY.match(text):
        raise Rejected("currency", "invalid_currency")
    return text


def amounts(amount_type: str, amount: Any, least: Any, most: Any) -> tuple[Decimal | None, Decimal | None,
                                                                            Decimal | None]:
    """A link's amount, or its least and most: a fixed link has only an amount, an open one only bounds."""
    if amount_type not in AMOUNT_TYPES:
        raise Rejected("amount_type", "invalid_amount_type")
    if amount_type == FIXED:
        fixed = money(amount, "amount")
        if fixed is None:
            raise Rejected("amount", "required")
        return fixed, None, None
    if amount not in (None, ""):
        raise Rejected("amount", "not_for_open_link")
    low, high = money(least, "min_amount"), money(most, "max_amount")
    if low is not None and high is not None and low > high:
        raise Rejected("max_amount", "below_minimum")
    return None, low, high


def uses(value: Any) -> int | None:
    if value is None or value == "":
        return None
    if not isinstance(value, int) or value < 1:
        raise Rejected("max_uses", "invalid_max_uses")
    return value


def payable(link: Link, now: datetime) -> str:
    """Why the link cannot be paid now (``inactive``, ``expired``, ``used_up``), or empty when it can."""
    if not link.active:
        return "inactive"
    if link.expires_at is not None and now >= link.expires_at:
        return "expired"
    if link.max_uses is not None and link.use_count >= link.max_uses:
        return "used_up"
    return ""


def to_pay(link: Link, asked: Any) -> Decimal:
    """How much a payment through the link is. A fixed link takes its amount; an open one what the payer chose,
    within its bounds. Nothing is rounded or guessed."""
    chosen = money(asked, "amount")
    if link.amount_type == FIXED:
        if chosen is not None and chosen != link.amount:
            raise Rejected("amount", "fixed_amount")
        return link.amount  # type: ignore[return-value]
    if chosen is None:
        raise Rejected("amount", "required")
    if link.min_amount is not None and chosen < link.min_amount:
        raise Rejected("amount", "below_minimum")
    if link.max_amount is not None and chosen > link.max_amount:
        raise Rejected("amount", "above_maximum")
    return chosen

