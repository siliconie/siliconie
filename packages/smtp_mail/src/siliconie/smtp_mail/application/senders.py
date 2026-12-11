"""Whom mail is sent from, for the place a message comes from."""
from __future__ import annotations

from typing import Any

from ..domain import rules

FROM = "smtp_mail.from_address"


def sender_for(ctx: Any) -> str | None:
    """The place's own sender address, or None for the server's (DEFAULT_FROM_EMAIL)."""
    return rules.sender(ctx.settings(FROM) or "")
