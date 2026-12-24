"""Which Claude account a place uses: the settings ``claude.*`` and the secret they point at."""
from __future__ import annotations

from typing import Any

from ..domain.rules import Account


def account_for(ctx: Any) -> Account | None:
    ref = ctx.settings("claude.api_key")
    key = str(ctx.secret(ref) or "") if ref else ""
    account = Account(key=key, model=str(ctx.settings("claude.model") or "").strip(),
                      base_url=str(ctx.settings("claude.base_url") or "").strip().rstrip("/"),
                      effort=str(ctx.settings("claude.effort") or "medium"))
    return account if account.complete else None
