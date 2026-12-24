"""Which Gemini account a place uses: the settings ``gemini.*`` and the secret they point at."""
from __future__ import annotations

from typing import Any

from ..domain.rules import Account


def account_for(ctx: Any) -> Account | None:
    ref = ctx.settings("gemini.api_key")
    key = str(ctx.secret(ref) or "") if ref else ""
    account = Account(key=key, model=str(ctx.settings("gemini.model") or "").strip(),
                      base_url=str(ctx.settings("gemini.base_url") or "").strip().rstrip("/"))
    return account if account.complete else None
