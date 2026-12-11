"""What a place can ask AzamPay besides moving money: the banks payouts can go to, the name on an account before
money goes to it, and the balance payouts draw on. Each uses the place's own AzamPay account; none moves money."""
from __future__ import annotations

import hashlib
from typing import Any

from siliconie.kernel import Conflict, Context, registry

from ..domain import rules
from ..domain.rules import Account
from .accounts import account_for
from .ports import Unreachable, api

BANKS_KEPT = 86400


def _account(ctx: Context) -> Account:
    account = account_for(ctx)
    if account is None or not account.disbursement_url.startswith("https://"):
        raise Conflict(code="azampay_not_set_up")
    return account


def _call(account: Account, method: str, path: str, body: Any = None) -> Any:
    try:
        status, answer = api().call(account, method, account.disbursement_url + path, body)
    except Unreachable:
        raise Conflict(code="azampay_unavailable") from None
    if status != 200:
        raise Conflict(code="azampay_unavailable")
    return answer


def banks(ctx: Context) -> list[dict[str, str]]:
    """The banks AzamPay pays out to, kept for a day."""
    account = _account(ctx)
    cache = registry.one("kernel.cache")
    key = "azampay:banks:" + hashlib.sha256(account.disbursement_url.encode()).hexdigest()[:32]
    kept = cache.get(key)
    if kept:
        return list(kept)
    found = rules.banks_of(_call(account, "GET", rules.BANKS_PATH))
    if found:
        cache.set(key, found, BANKS_KEPT)
    return found


def look_up(ctx: Context, bank: str, number: str) -> str:
    """The name on an account at a bank or mobile network; empty when AzamPay found none."""
    account = _account(ctx)
    bank, number = (bank or "").strip(), "".join((number or "").split())
    if not bank or not number or len(bank) > 60 or len(number) > 40:
        raise Conflict(code="azampay_lookup_incomplete")
    try:
        bank = rules.network_of(bank, "").lower()  # a mobile network, by AzamPay's name for it
        number = rules.phone(number, account.number_format)
    except (rules.UnknownNetwork, rules.BadNumber):
        pass  # a bank, as AzamPay names it
    return rules.looked_up(_call(account, "POST", rules.LOOKUP_PATH, {"bankName": bank, "accountNumber": number}))


def balance(ctx: Context, bank: str = "") -> dict[str, Any]:
    """The balance payouts draw on, at the wallet or bank they are paid from."""
    account = _account(ctx)
    bank = (bank or account.payout_bank or "azampesa").strip().lower()
    if not bank.isalnum() or len(bank) > 30:
        raise Conflict(code="azampay_lookup_incomplete")
    found = rules.balance_of(_call(account, "GET", rules.BALANCE_PATH + bank))
    return {"bank": bank, "balance": None if found is None else str(found)}
