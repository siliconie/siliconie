"""Which Flutterwave account a place uses: the settings ``flutterwave.*`` and the secrets they point at."""
from __future__ import annotations

from typing import Any

from ..domain.rules import SANDBOX, STANDARD, TOKEN_URL, Account


def _secret(ctx: Any, key: str) -> str:
    ref = ctx.settings(key)
    return str(ctx.secret(ref) or "") if ref else ""


def _text(ctx: Any, key: str) -> str:
    return str(ctx.settings(key) or "").strip()


def account_for(ctx: Any) -> Account | None:
    """The account here, or None when it is not set up."""
    currencies = tuple(c.strip().upper() for c in _text(ctx, "flutterwave.currencies").split(",") if c.strip())
    account = Account(client_id=_text(ctx, "flutterwave.client_id"),
                      client_secret=_secret(ctx, "flutterwave.client_secret"),
                      base_url=(_text(ctx, "flutterwave.base_url") or SANDBOX).rstrip("/"),
                      token_url=_text(ctx, "flutterwave.token_url") or TOKEN_URL,
                      currencies=currencies or ("TZS",), payouts=bool(ctx.settings("flutterwave.payouts")),
                      email_domain=_text(ctx, "flutterwave.email_domain") or "example.com",
                      redirect_url=_text(ctx, "flutterwave.redirect_url"),
                      cards=bool(ctx.settings("flutterwave.cards")),
                      secret_key=_secret(ctx, "flutterwave.secret_key"),
                      standard_url=(_text(ctx, "flutterwave.standard_url") or STANDARD).rstrip("/"),
                      checkout_minutes=int(ctx.settings("flutterwave.checkout_minutes") or 60))
    return account if account.complete else None


def webhook_secret(ctx: Any) -> str:
    return _secret(ctx, "flutterwave.webhook_secret")
