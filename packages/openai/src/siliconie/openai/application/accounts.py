"""Which ChatGPT (OpenAI) account a place uses: the settings ``openai.*`` and the secret they point at."""
from __future__ import annotations

from typing import Any

from ..domain.rules import Account


def account_for(ctx: Any) -> Account | None:
    ref = ctx.settings("openai.api_key")
    key = str(ctx.secret(ref) or "") if ref else ""
    account = Account(key=key, model=str(ctx.settings("openai.model") or "").strip(),
                      base_url=str(ctx.settings("openai.base_url") or "").strip().rstrip("/"))
    return account if account.complete else None
