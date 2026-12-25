"""SonicPesa's callbacks. They are signed with the business's own secret, which a platform serving many businesses
may not hold, so one is never believed: it only names the transaction, and payments asks SonicPesa for its state."""
from __future__ import annotations

import json

from siliconie.payments.interface.providers import NotSetUp, Outcome

from ..domain import rules


def read(body: bytes) -> list[Outcome]:
    try:
        raw = json.loads(body or b"{}")
    except ValueError:
        raise NotSetUp() from None
    reference = rules.callback_reference(raw)
    if not reference:
        return []
    return [Outcome(succeeded=raw.get("event") == "payment.succeeded", id=reference, provider_ref=reference,
                    confirmed=False)]
