"""Firebase Cloud Messaging (HTTP v1): the provider notifications sends phone pushes through."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from siliconie.kernel import plugin, registry
from siliconie.notifications.interface.providers import AddressGone, NotSetUp, Outgoing, Provider, Sent

from ..application.accounts import account_for
from ..domain import rules

SEND = "https://fcm.googleapis.com/v1/projects/{project}/messages:send"
TIMEOUT = 15  # seconds


def signer(private_key: str):
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding

    key = serialization.load_pem_private_key(private_key.encode(), password=None)
    return lambda data: key.sign(data, padding.PKCS1v15(), hashes.SHA256())


def post(url: str, body: bytes, headers: dict[str, str]) -> tuple[int, dict[str, Any]]:
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as answer:  # noqa: S310 - fixed https addresses
            return answer.status, json.loads(answer.read() or b"{}")
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, json.loads(exc.read() or b"{}")
        except ValueError:
            return exc.code, {}


@plugin("firebase_push")
class FirebasePush(Provider):
    """Phone pushes to Android, iOS and web apps through Firebase. Its service account (the JSON file Firebase
    gives) is the secret the setting ``firebase_push.service_account`` names."""

    channel = "push"
    address = "device"
    label = "Firebase Cloud Messaging"

    def ready(self, ctx: Any) -> bool:
        return account_for(ctx) is not None

    def _token(self, found: dict[str, Any]) -> str:
        cache = registry.one("kernel.cache")
        key = f"firebase_push:token:{found['client_email']}"
        cached = cache.get(key)
        if cached:
            return cached
        signed = rules.assertion(found, int(time.time()), signer(found["private_key"]))
        body = urllib.parse.urlencode({"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                                       "assertion": signed}).encode()
        status, answer = post(found["token_uri"], body, {"Content-Type": "application/x-www-form-urlencoded"})
        if status != 200 or not answer.get("access_token"):
            raise RuntimeError(f"Firebase refused the service account ({status})")
        cache.set(key, answer["access_token"], max(60, int(answer.get("expires_in", 3600)) - 300))
        return answer["access_token"]

    def send(self, ctx: Any, to: str, message: Outgoing) -> Sent:
        found = account_for(ctx)
        if found is None:
            raise NotSetUp()
        body = rules.message(to, message.subject, message.body, message.data)
        status, answer = post(SEND.format(project=found["project_id"]), json.dumps(body).encode(),
                              {"Authorization": f"Bearer {self._token(found)}", "Content-Type": "application/json"})
        if status == 200:
            return Sent(provider_id=str(answer.get("name", "")))
        if rules.gone(status, answer):
            raise AddressGone()
        raise RuntimeError(f"Firebase did not take the message ({status} {rules.error_code(answer)})")
