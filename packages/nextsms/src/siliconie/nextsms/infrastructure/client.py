"""NEXT SMS (messaging-service.co.tz): the provider notifications sends text messages through, and where its
delivery reports arrive."""
from __future__ import annotations

import hmac
import json
import logging
import urllib.error
import urllib.request
from typing import Any

from siliconie.kernel import Forbidden, Incoming, plugin
from siliconie.notifications.interface.providers import AddressGone, NotSetUp, Outgoing, Provider, Receipt, Sent

from ..application.accounts import account_for, verify_token
from ..domain import rules

TIMEOUT = 15  # seconds
log = logging.getLogger("siliconie.nextsms")


def post(url: str, body: bytes, headers: dict[str, str]) -> tuple[int, Any]:
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as answer:  # noqa: S310 - a fixed https address
            return answer.status, json.loads(answer.read() or b"{}")
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, json.loads(exc.read() or b"{}")
        except ValueError:
            return exc.code, {}


@plugin("nextsms")
class NextSms(Provider):
    """Text messages from the sender name the setting ``nextsms.sender_id`` gives, with the API token (or the
    older username and password) the settings name. Delivery reports come to
    ``/api/v1/hooks/notifications.nextsms`` and must carry the Verify Token."""

    channel = "sms"
    address = "phone"
    label = "NEXT SMS (messaging-service.co.tz)"
    regions = ("TZ",)
    receipts = True

    def ready(self, ctx: Any) -> bool:
        return account_for(ctx) is not None

    def send(self, ctx: Any, to: str, message: Outgoing) -> Sent:
        account = account_for(ctx)
        if account is None:
            raise NotSetUp()
        payload = {"from": account.sender, "to": rules.number(to), "text": message.text or message.body}
        status, body = post(rules.BASE + account.path, json.dumps(payload).encode(),
                            {"Authorization": account.authorization, "Accept": "application/json",
                             "Content-Type": "application/json"})
        if status == 401:
            raise NotSetUp()  # a wrong or switched-off token: the next provider, not a retry
        if status != 200:
            raise RuntimeError(f"NEXT SMS did not take the message ({status})")
        try:
            found = rules.answer(body)
            rules.judge(found)
        except rules.WrongNumber:
            raise AddressGone() from None
        except rules.SenderRefused:
            log.warning("NEXT SMS refused the sender name %s", account.sender)
            raise NotSetUp() from None
        except ValueError:
            raise RuntimeError("NEXT SMS gave an answer it does not document") from None
        return Sent(provider_id=found.message_id)

    def receive(self, ctx: Any, incoming: Incoming) -> list[Receipt]:
        expected = verify_token(ctx)
        if expected is None:
            raise NotSetUp()
        try:
            body = json.loads(incoming.body or b"{}")
        except ValueError:
            raise Forbidden() from None
        given = str(body.get("token") or "") if isinstance(body, dict) else ""
        if not hmac.compare_digest(given.encode(), expected.encode()):
            raise Forbidden()
        found = rules.report(body)
        if found is None:
            return []
        message_id, delivered, detail = found
        return [Receipt(provider_id=message_id, delivered=delivered, detail=detail)]
