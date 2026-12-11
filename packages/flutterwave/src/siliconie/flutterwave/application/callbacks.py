"""Flutterwave's webhooks. One is believed only when its signature checks out with the secret hash, which only
Flutterwave and the platform hold. A final state settles the payment; anything else is ignored."""
from __future__ import annotations

import json
from typing import Any, Mapping

from siliconie.payments.interface.providers import NotSetUp, Outcome

from ..domain import rules
from .accounts import webhook_secret


def _header(headers: Mapping[str, str], name: str) -> str:
    return next((str(v) for k, v in headers.items() if k.lower() == name), "")


def read(ctx: Any, body: bytes, headers: Mapping[str, str]) -> list[Outcome]:
    if not rules.signed(webhook_secret(ctx), body, _header(headers, "flutterwave-signature")):
        raise NotSetUp()
    try:
        data = rules.data_of(json.loads(body or b"{}"))
    except ValueError:
        raise NotSetUp() from None
    theirs = str(data.get("id") or "")
    meta = data.get("meta") if isinstance(data.get("meta"), Mapping) else {}
    ours = rules.our_id(meta.get("payment"))
    found = rules.state_of(data)
    if not (theirs or ours) or found is None:
        return []
    return [Outcome(succeeded=found, id=ours, provider_ref=theirs, detail="" if found else rules.failure_of(data))]
