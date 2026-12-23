"""DPO's notices: the payer coming back from its page, or the server-to-server notice DPO can send when it is
asked to in DPO's portal. Neither is signed, so one is never believed: it only names the payment, and payments ask
DPO (``verifyToken``) how it went."""
from __future__ import annotations

import json
from typing import Any, Mapping
from urllib.parse import parse_qs

from siliconie.payments.interface.providers import NotSetUp, Outcome

from ..domain import rules


def read(body: bytes, query: Mapping[str, str]) -> list[Outcome]:
    data: dict[str, Any] = dict(query)
    text = (body or b"").strip()
    if text.startswith(b"<"):
        try:
            data.update(rules.read(text))
        except rules.Unreadable:
            raise NotSetUp() from None
    elif text.startswith(b"{"):
        try:
            found = json.loads(text)
        except ValueError:
            raise NotSetUp() from None
        if isinstance(found, Mapping):
            data.update(found)
    elif text:
        data.update({k: v[0] for k, v in parse_qs(text.decode("utf-8", "replace")).items()})
    ours = rules.our_id(str(data.get("CompanyRef") or data.get("companyRef") or ""))
    token = str(data.get("TransactionToken") or data.get("TransID") or "")
    if not ours and not token:
        return []
    return [Outcome(succeeded=True, id=ours, provider_ref=token, confirmed=False)]
