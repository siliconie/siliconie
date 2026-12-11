"""Which M-Pesa account a place uses: the settings ``vodacom.*`` and the secrets they point at."""
from __future__ import annotations

from typing import Any

from ..domain.rules import HOST, SANDBOX, Account


def _secret(ctx: Any, key: str) -> str:
    ref = ctx.settings(key)
    return str(ctx.secret(ref) or "") if ref else ""


def _text(ctx: Any, key: str) -> str:
    return str(ctx.settings(key) or "").strip()


def account_for(ctx: Any) -> Account | None:
    """The account here, or None when it is not set up."""
    account = Account(api_key=_secret(ctx, "vodacom.api_key"), public_key=_text(ctx, "vodacom.public_key"),
                      shortcode=_text(ctx, "vodacom.shortcode"),
                      payout_shortcode=_text(ctx, "vodacom.payout_shortcode"),
                      environment=_text(ctx, "vodacom.environment") or SANDBOX,
                      market=_text(ctx, "vodacom.market") or "vodacomTZN",
                      country=_text(ctx, "vodacom.country") or "TZN", origin=_text(ctx, "vodacom.origin") or "*",
                      host=_text(ctx, "vodacom.host") or HOST)
    return account if account.complete else None


def callback_token(ctx: Any) -> str:
    return _secret(ctx, "vodacom.callback_token")
