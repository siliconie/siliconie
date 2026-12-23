"""Which DPO account a place uses: the settings ``dpo.*`` and the secret they point at."""
from __future__ import annotations

from typing import Any

from ..domain.rules import LIVE, PAY_PAGE, Account


def _text(ctx: Any, key: str) -> str:
    return str(ctx.settings(key) or "").strip()


def account_for(ctx: Any) -> Account | None:
    """The account here, or None when it is not set up."""
    ref = ctx.settings("dpo.company_token")
    token = str(ctx.secret(ref) or "") if ref else ""
    currencies = tuple(c.strip().upper() for c in _text(ctx, "dpo.currencies").split(",") if c.strip()) or ("TZS",)
    account = Account(company_token=token, service_type=_text(ctx, "dpo.service_type"),
                      base_url=_text(ctx, "dpo.base_url") or LIVE, pay_url=_text(ctx, "dpo.pay_url") or PAY_PAGE,
                      currencies=currencies, mobile=bool(ctx.settings("dpo.mobile")),
                      country=(_text(ctx, "dpo.country") or "TZ").upper(),
                      redirect_url=_text(ctx, "dpo.redirect_url"),
                      minutes=int(ctx.settings("dpo.checkout_minutes") or 60))
    return account if account.complete else None
