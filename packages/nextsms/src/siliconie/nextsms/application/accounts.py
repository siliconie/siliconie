"""Finding the NEXT SMS account for the place a message comes from."""
from __future__ import annotations

import base64
from dataclasses import dataclass
from typing import Any

from ..domain import rules

SENDER, TOKEN, LOGIN = "nextsms.sender_id", "nextsms.api_token", "nextsms.login"
VERIFY, TEST = "nextsms.verify_token", "nextsms.test_mode"


@dataclass(frozen=True)
class Account:
    sender: str
    authorization: str  # the whole Authorization header
    path: str  # where a text is sent

    def __repr__(self) -> str:  # never show the credentials
        return f"Account(sender={self.sender!r}, path={self.path!r})"


def _secret(ctx: Any, setting: str) -> str | None:
    ref = ctx.settings(setting)
    return ctx.secret(ref) if ref else None


def account_for(ctx: Any) -> Account | None:
    """The account set here (a place may use its own), or None without a sender name or credentials. An API
    token is used when there is one (API v2); otherwise ``username:password`` (API v1, as older accounts do)."""
    sender = rules.sender(ctx.settings(SENDER) or "")
    if sender is None:
        return None
    test = "-test" if ctx.settings(TEST) else ""
    token = (_secret(ctx, TOKEN) or "").strip()
    if token:
        return Account(sender, f"Bearer {token}", rules.SEND["v2" + test])
    login = (_secret(ctx, LOGIN) or "").strip()
    if ":" in login and not test:  # API v1 has no test address: test mode needs a token
        basic = base64.b64encode(login.encode()).decode()
        return Account(sender, f"Basic {basic}", rules.SEND["v1" + test])
    return None


def verify_token(ctx: Any) -> str | None:
    """The Verify Token delivery reports must carry."""
    return (_secret(ctx, VERIFY) or "").strip() or None
