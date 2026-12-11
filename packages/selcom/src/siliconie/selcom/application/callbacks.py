"""Selcom's callbacks. Selcom does not sign them, so one is never believed: it only names the order, and payments
asks Selcom for its state. When the platform set a token, a callback must carry it as ``?token=``."""
from __future__ import annotations

import hmac
import json
from typing import Any, Mapping

from siliconie.payments.interface.providers import NotSetUp, Outcome

from ..domain import rules
from .accounts import callback_token


def read(ctx: Any, body: bytes, query: Mapping[str, str]) -> list[Outcome]:
    token = callback_token(ctx)
    if token and not hmac.compare_digest(str(query.get("token") or "").encode(), token.encode()):
        raise NotSetUp()
    try:
        data = json.loads(body or b"{}")
    except ValueError:
        raise NotSetUp() from None
    if not isinstance(data, Mapping):
        raise NotSetUp()
    ref = str(data.get("order_id") or data.get("orderid") or data.get("transid") or "")
    ours = rules.our_id(ref)
    if not ours:
        return []
    return [Outcome(succeeded=rules.hinted(data), id=ours, provider_ref=ref, confirmed=False)]
