"""Flutterwave's webhooks. A v4 webhook is believed only when its signature checks out with the secret hash, which
only Flutterwave and the platform hold: a final state settles the payment. A hosted checkout's webhook carries the
secret hash itself as ``verif-hash``; it is never believed, only kept as Flutterwave's id for the payment, which
payments then verify with Flutterwave. Anything else is ignored."""
from __future__ import annotations

import json
from typing import Any, Mapping

from siliconie.payments.interface.providers import NotSetUp, Outcome

from ..domain import rules
from .accounts import webhook_secret


def _header(headers: Mapping[str, str], name: str) -> str:
    return next((str(v) for k, v in headers.items() if k.lower() == name), "")


def _checkout(data: Mapping[str, Any]) -> list[Outcome]:
    ours, theirs = rules.our_id(data.get("tx_ref")), rules.their_id(data.get("id"))
    if not (ours and theirs):
        return []
    return [Outcome(succeeded=False, id=ours, provider_ref=theirs, confirmed=False)]


def read(ctx: Any, body: bytes, headers: Mapping[str, str]) -> list[Outcome]:
    secret, hashed = webhook_secret(ctx), _header(headers, "verif-hash")
    if hashed and not _header(headers, "flutterwave-signature"):
        if not rules.hashed(secret, hashed):
            raise NotSetUp()
        try:
            return _checkout(rules.data_of(json.loads(body or b"{}")))
        except ValueError:
            raise NotSetUp() from None
    if not rules.signed(secret, body, _header(headers, "flutterwave-signature")):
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
