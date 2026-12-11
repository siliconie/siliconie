"""Finding the Firebase service account for the place a message comes from."""
from __future__ import annotations

import logging
from typing import Any

from ..domain import rules

log = logging.getLogger("siliconie.firebase_push")

SETTING = "firebase_push.service_account"


def account_for(ctx: Any) -> dict[str, Any] | None:
    """The service account named by the setting here (a place may use its own), or None when there is none."""
    ref = ctx.settings(SETTING)
    raw = ctx.secret(ref) if ref else None
    if not raw:
        return None
    try:
        return rules.account(raw)
    except rules.NotAnAccount:
        log.warning("the Firebase secret is not a service account JSON file")
        return None
