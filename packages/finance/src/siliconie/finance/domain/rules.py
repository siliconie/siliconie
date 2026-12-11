"""Finance's rules, free of Django: what an account and an entry may be, which way amounts make a balance grow,
and the lines that book a payment."""
from __future__ import annotations

import re
from collections.abc import Iterable
from decimal import Decimal, InvalidOperation
from typing import Any

from .entities import BANK, MOBILE_MONEY, TYPES, Account, Line
from .errors import Rejected

ZERO = Decimal("0")
MAX_LINES = 100
MAX_AMOUNT = Decimal("9999999999999.99")
_CODE = re.compile(r"^[0-9A-Za-z][0-9A-Za-z.\-]{0,19}$")
_CURRENCY = re.compile(r"^[A-Z]{3}$")


def clean_code(value: str) -> str:
    code = (value or "").strip()
    if not _CODE.match(code):
        raise Rejected("code", "invalid_account_code")
    return code


def clean_name(value: str) -> str:
    name = " ".join((value or "").split())
    if not name or len(name) > 100:
        raise Rejected("name", "invalid_account_name")
    return name


def clean_type(value: str) -> str:
    if value not in TYPES:
        raise Rejected("type", "invalid_account_type")
    return value


def clean_memo(value: str, field: str = "memo") -> str:
    memo = " ".join((value or "").split())
    if len(memo) > 200:
        raise Rejected(field, "memo_too_long")
    return memo


def clean_currency(value: str) -> str:
    code = (value or "").strip().upper()
    if not _CURRENCY.match(code):
        raise Rejected("currency", "invalid_book_currency")
    return code


def amount(value: Any, field: str = "amount", *, zero: bool = False) -> Decimal:
    """An amount with at most two decimals: above zero, or zero too when ``zero``."""
    if value in (None, ""):
        if zero:
            return ZERO
        raise Rejected(field, "invalid_entry_amount")
    try:
        found = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise Rejected(field, "invalid_entry_amount") from None
    if (not found.is_finite() or found < 0 or (found == 0 and not zero) or found > MAX_AMOUNT
            or found != found.quantize(Decimal("0.01"))):
        raise Rejected(field, "invalid_entry_amount")
    return found.quantize(Decimal("0.01"))


def check_lines(lines: list[Line]) -> None:
    """An entry has two lines or more, each a debit or a credit, and its debits equal its credits."""
    if len(lines) < 2:
        raise Rejected("lines", "too_few_lines")
    if len(lines) > MAX_LINES:
        raise Rejected("lines", "too_many_lines")
    for line in lines:
        if (line.debit > 0) == (line.credit > 0):
            raise Rejected("lines", "line_one_side")
    if sum((x.debit for x in lines), ZERO) != sum((x.credit for x in lines), ZERO):
        raise Rejected("lines", "entry_unbalanced")


def check_accounts(lines: Iterable[Line], accounts: dict[Any, Account]) -> None:
    """Every line's account is one of this book's, still in use."""
    for line in lines:
        account = accounts.get(line.account_id)
        if account is None or not account.active:
            raise Rejected("lines", "unknown_account")


def reversed_lines(lines: Iterable[Line]) -> list[Line]:
    return [Line(account_id=x.account_id, debit=x.credit, credit=x.debit, memo=x.memo) for x in lines]


def balance(account: Account, debit: Decimal, credit: Decimal) -> Decimal:
    """An account's balance, the way it grows: debits less credits for assets and expenses, the other way for
    the rest."""
    return debit - credit if account.debit_normal else credit - debit


def money_role(method: str) -> str:
    """The account money moved by a payment method lands in: mobile money, else the bank (cards settle there)."""
    return MOBILE_MONEY if method == MOBILE_MONEY else BANK


def payment_lines(kind: str, value: Decimal, money: Account, other: Account, memo: str) -> list[Line]:
    """A charge brings money into ``money`` from ``other``; a payout or a refund sends it out to ``other``."""
    if kind == "charge":
        return [Line(money.id, debit=value, memo=memo), Line(other.id, credit=value, memo=memo)]
    return [Line(other.id, debit=value, memo=memo), Line(money.id, credit=value, memo=memo)]
