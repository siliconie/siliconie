"""AzamPay for a place (the ``manage`` audience): the banks payouts can go to, the name on an account, and the
balance payouts draw on, through the place's own AzamPay account."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from siliconie.kernel import Context, Limit, query

from ..application import tools

MANAGE = ["manage"]
BANKS = "azampay.banks.read"
BALANCE = "azampay.balance.read"
PERMISSIONS = [BANKS, BALANCE]


@query("azampay.bank.list", permission=BANKS, audiences=MANAGE)
def bank_list(ctx: Context) -> dict[str, Any]:
    """The banks AzamPay pays out to. ``code`` is what a bank payout gives as its network."""
    return {"items": tools.banks(ctx)}


@dataclass
class Lookup:
    bank: str  # a bank's code from azampay.bank.list, or a mobile network such as "Airtel"
    account: str  # the account number, or phone number


@query("azampay.account.lookup", permission=BANKS, audiences=MANAGE, limits=(Limit(30, 60),))
def account_lookup(ctx: Context, data: Lookup) -> dict[str, Any]:
    """The name on an account, to check before sending money to it. ``name`` is empty when AzamPay found none."""
    return {"name": tools.look_up(ctx, data.bank, data.account)}


@dataclass
class Balance:
    bank: str = ""  # empty: the wallet or bank payouts are paid from (azampay.payout_bank)


@query("azampay.balance.show", permission=BALANCE, audiences=MANAGE, limits=(Limit(30, 60),))
def balance_show(ctx: Context, data: Balance) -> dict[str, Any]:
    """What this place's AzamPay account holds for payouts. ``balance`` is null when AzamPay did not say."""
    return tools.balance(ctx, data.bank)


OPERATIONS = [bank_list, account_lookup, balance_show]
