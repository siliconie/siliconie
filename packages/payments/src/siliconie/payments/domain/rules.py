"""Payments' rules, free of Django: what an amount, a currency, an account and a purpose may be, which provider
carries a payment, how a payment's status may change, and how much of a charge may still be given back."""
from __future__ import annotations

import re
from collections.abc import Iterable
from decimal import Decimal, InvalidOperation
from typing import Any

from .entities import (CARD, CHARGE, EXPIRED, FAILED, METHODS, MOBILE_MONEY, PENDING, SENT, SUCCEEDED, WALLET,
                       Payment)
from .errors import Rejected

MAX_AMOUNT = Decimal("9999999999999.99")
_CURRENCY = re.compile(r"^[A-Z]{3}$")
_PHONE = re.compile(r"^\+?[0-9]{9,15}$")
_ACCOUNT = re.compile(r"^[A-Za-z0-9\-]{4,40}$")
_EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$")
PAYER_FIELDS = {"name": 100, "email": 100, "phone": 20, "address": 200, "city": 60, "region": 60, "postcode": 20,
                "country": 2}
_NETWORK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _\-]{0,29}$")
_PURPOSE = re.compile(r"^[a-z][a-z0-9_]{0,39}(\.[a-z][a-z0-9_]{0,39}){1,3}$")

# Which status may follow which. A payment that expired may still succeed or fail when a late answer comes.
MOVES = {
    PENDING: {SENT, SUCCEEDED, FAILED},
    SENT: {SUCCEEDED, FAILED, EXPIRED},
    EXPIRED: {SUCCEEDED, FAILED},
    SUCCEEDED: set(),
    FAILED: set(),
}


def clean_amount(value: Any) -> Decimal:
    """A positive amount with at most two decimals, such as 2000 or 2000.50."""
    try:
        amount = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise Rejected("amount", "invalid_amount") from None
    if not amount.is_finite() or amount <= 0 or amount > MAX_AMOUNT:
        raise Rejected("amount", "invalid_amount")
    if amount.as_tuple().exponent < -2 and amount != amount.quantize(Decimal("0.01")):
        raise Rejected("amount", "invalid_amount")
    return amount.quantize(Decimal("0.01"))


def clean_currency(value: str) -> str:
    code = (value or "").strip().upper()
    if not _CURRENCY.match(code):
        raise Rejected("currency", "invalid_currency")
    return code


def clean_method(value: str) -> str:
    if value not in METHODS:
        raise Rejected("method", "invalid_method")
    return value


def clean_account(method: str, value: str) -> str:
    """A phone number for mobile money (digits, with or without a leading +), otherwise an account number; the
    spaces people write them with are dropped."""
    if method == WALLET:  # whose wallet it is comes from the payment's person, never from what was typed
        return WALLET
    if method == CARD:  # who pays by card: their email, or phone number
        text = (value or "").strip()
        if _EMAIL.match(text) and len(text) <= 100:
            return text.lower()
        text = re.sub(r"[\s().\-]", "", text)
        if not _PHONE.match(text):
            raise Rejected("account", "invalid_account")
        return text
    text = re.sub(r"[\s().\-]", "", value or "") if method == MOBILE_MONEY else re.sub(r"\s", "", value or "")
    if not (_PHONE if method == MOBILE_MONEY else _ACCOUNT).match(text):
        raise Rejected("account", "invalid_account")
    return text


def clean_payer(values: Any) -> dict[str, str]:
    """What a payer told about themselves for a provider's page: known fields only, each short, as text."""
    if values in (None, ""):
        return {}
    if not isinstance(values, dict):
        raise Rejected("payer", "invalid_payer")
    out = {}
    for key, value in values.items():
        most = PAYER_FIELDS.get(key)
        if most is None or not isinstance(value, str):
            raise Rejected("payer", "invalid_payer")
        text = " ".join(value.split())
        if len(text) > most:
            raise Rejected("payer", "invalid_payer")
        if text:
            out[key] = text.upper() if key == "country" else text
    if "email" in out and not _EMAIL.match(out["email"]):
        raise Rejected("payer", "invalid_payer")
    return out


def clean_return_url(value: str) -> str:
    """Where a provider's page sends the payer back to: an https address."""
    text = (value or "").strip()
    if text and (not text.startswith("https://") or len(text) > 500 or any(c.isspace() for c in text)):
        raise Rejected("return_url", "invalid_return_url")
    return text


def clean_network(value: str) -> str:
    text = (value or "").strip()
    if text and not _NETWORK.match(text):
        raise Rejected("network", "invalid_network")
    return text


def clean_text(field: str, value: str, most: int) -> str:
    text = " ".join((value or "").split())
    if len(text) > most:
        raise Rejected(field, "too_long")
    return text


def check_purpose(value: str) -> str:
    """What a package takes a payment for: its own name and a word, such as ``finance.invoice``; or nothing."""
    if value and not _PURPOSE.match(value):
        raise Rejected("purpose", "invalid_payment_purpose")
    return value or ""


def mask(account: str) -> str:
    """A number with all but its last three digits hidden, for people who only need to recognise it."""
    return "•" * max(len(account) - 3, 0) + account[-3:]


def route(installed: Iterable[str], chosen: list[str] | None) -> list[str]:
    """The providers tried here, in order: the chosen ones that are installed, else every one installed."""
    names = list(installed)
    if not chosen:
        return names
    return [n for n in dict.fromkeys(chosen) if n in names]


def serves(methods: Iterable[str], currencies: Iterable[str], networks: Iterable[str], method: str,
           currency: str, network: str) -> bool:
    """Whether a provider takes this method, currency and network. An empty list takes any."""
    methods, currencies, networks = list(methods), list(currencies), [n.lower() for n in networks]
    return ((not methods or method in methods) and (not currencies or currency in currencies)
            and (not network or not networks or network.lower() in networks))


def can_move(status: str, to: str) -> bool:
    return to in MOVES.get(status, set())


def refundable(charge: Payment, refunding: Decimal) -> Decimal:
    """How much of a charge may still be given back: what was paid, less what was given back or is being."""
    if charge.kind != CHARGE or charge.status != SUCCEEDED:
        return Decimal("0")
    return max(charge.amount - charge.refunded - refunding, Decimal("0"))


def check_refund(charge: Payment, amount: Decimal, refunding: Decimal) -> None:
    if charge.kind != CHARGE or charge.status != SUCCEEDED:
        raise Rejected("payment", "not_refundable")
    if amount > refundable(charge, refunding):
        raise Rejected("amount", "refund_too_large")
