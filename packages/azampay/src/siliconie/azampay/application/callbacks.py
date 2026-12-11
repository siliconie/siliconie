"""Whether a callback really comes from AzamPay, and what it says.

A checkout callback is believed when its RSA signature checks out with AzamPay's public key, or when it carries
what the platform set for callbacks (a token in the hook's address, AzamPay's user and password). A payout
callback carries no signature, so it only makes payments ask AzamPay for the payout's state."""
from __future__ import annotations

import hmac
import json
from typing import Any, Callable, Mapping

from siliconie.payments.interface.providers import NotSetUp, Outcome

from ..domain import rules
from .accounts import callback_checks


def _same(given: Any, wanted: str) -> bool:
    return bool(wanted) and hmac.compare_digest(str(given or "").encode(), wanted.encode())


def read(ctx: Any, body: bytes, query: Mapping[str, str], verify: Callable[[str, str, list[bytes]], bool],
         public_key: Callable[[str], str]) -> list[Outcome]:
    """The outcomes in a callback. ``verify(public_key, signature, texts)`` checks a signature;
    ``public_key(checkout_url)`` fetches AzamPay's key. Raises NotSetUp when it cannot be believed."""
    try:
        data = json.loads(body or b"{}")
    except ValueError:
        raise NotSetUp() from None
    if not isinstance(data, Mapping):
        raise NotSetUp()
    checks = callback_checks(ctx)
    if checks["token"] and not _same(query.get("token"), checks["token"]):
        raise NotSetUp()
    if checks["user"] and not (_same(data.get("user"), checks["user"]) and _same(data.get("password"),
                                                                                    checks["password"])):
        raise NotSetUp()
    if "pgReferenceId" in data or "initiatorReferenceId" in data:  # a payout's callback: unsigned
        return [Outcome(succeeded=bool(rules.succeeded(data.get("status"))),
                        id=rules.our_id(data.get("initiatorReferenceId")),
                        provider_ref=str(data.get("pgReferenceId") or ""), confirmed=False)]
    signature = str(data.get("signature") or "")
    if signature:
        key = checks["public_key"] or public_key(checks["checkout_url"])
        if not key or not verify(key, signature, rules.signed_texts(data)):
            raise NotSetUp()
    elif not (checks["token"] or checks["user"]):
        raise NotSetUp()  # nothing shows it is genuine
    found = rules.succeeded(data.get("transactionstatus"))
    if found is None:
        return []
    return [Outcome(succeeded=found, id=rules.our_id(data.get("utilityref"), data.get("externalreference")),
                    provider_ref=str(data.get("reference") or data.get("transid") or ""),
                    detail="" if found else str(data.get("message") or "")[:200])]
