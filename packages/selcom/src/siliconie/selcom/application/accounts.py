"""Which Selcom account a place uses: the settings ``selcom.*`` and the secrets they point at."""
from __future__ import annotations

from typing import Any

from ..domain.rules import LIVE, Account, cash_in_codes


def _secret(ctx: Any, key: str) -> str:
    ref = ctx.settings(key)
    return str(ctx.secret(ref) or "") if ref else ""


def _text(ctx: Any, key: str) -> str:
    return str(ctx.settings(key) or "").strip()


def account_for(ctx: Any) -> Account | None:
    """The account here, or None when it is not set up."""
    account = Account(api_key=_secret(ctx, "selcom.api_key"), api_secret=_secret(ctx, "selcom.api_secret"),
                      vendor=_text(ctx, "selcom.vendor"), base_url=(_text(ctx, "selcom.base_url") or LIVE).rstrip("/"),
                      payouts=bool(ctx.settings("selcom.payouts")),
                      email_domain=_text(ctx, "selcom.email_domain") or "example.com",
                      webhook_url=_text(ctx, "selcom.webhook_url"), cards=bool(ctx.settings("selcom.cards")),
                      checkout_minutes=int(ctx.settings("selcom.checkout_minutes") or 60),
                      pin=_secret(ctx, "selcom.vendor_pin"),
                      cash_in_codes=cash_in_codes(_text(ctx, "selcom.cash_in_codes")),
                      return_url=_text(ctx, "selcom.return_url"))
    return account if account.complete else None


def callback_token(ctx: Any) -> str:
    return _secret(ctx, "selcom.callback_token")
