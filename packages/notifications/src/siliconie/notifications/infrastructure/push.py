"""Phone push: Firebase Cloud Messaging, and a log for development.

Firebase reads a service account (the JSON file Firebase gives) from the secret named by the setting
``notifications.push.firebase``, ``secret://notifications/firebase`` unless changed. With no such secret, pushes
are not sent and say so. Choose the log instead with ``SILICONIE["plugins"]["notifications.push"] = ["log"]``.
"""
from __future__ import annotations

import base64
import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from siliconie.kernel import plugin, registry

from ..application.ports import NotSetUp, Push, PushMessage, TokenGone
from ..domain.entities import Device

log = logging.getLogger("siliconie.notifications")

SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
SEND = "https://fcm.googleapis.com/v1/projects/{project}/messages:send"
TIMEOUT = 15  # seconds
GONE = {"UNREGISTERED", "NOT_FOUND"}


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def assertion(account: dict[str, Any], at: int) -> str:
    """A signed JWT that asks Google for an access token for Firebase messaging."""
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding

    header = {"alg": "RS256", "typ": "JWT"}
    if account.get("private_key_id"):
        header["kid"] = account["private_key_id"]
    claims = {"iss": account["client_email"], "scope": SCOPE, "aud": account["token_uri"], "iat": at,
              "exp": at + 3600}
    signing_input = f"{_b64(json.dumps(header).encode())}.{_b64(json.dumps(claims).encode())}"
    key = serialization.load_pem_private_key(account["private_key"].encode(), password=None)
    signature = key.sign(signing_input.encode(), padding.PKCS1v15(), hashes.SHA256())
    return f"{signing_input}.{_b64(signature)}"


def _post(url: str, body: bytes, headers: dict[str, str]) -> tuple[int, dict[str, Any]]:
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as answer:  # noqa: S310 - fixed https addresses
            return answer.status, json.loads(answer.read() or b"{}")
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, json.loads(exc.read() or b"{}")
        except ValueError:
            return exc.code, {}


def _error_code(answer: dict[str, Any]) -> str:
    error = answer.get("error") or {}
    for detail in error.get("details") or []:
        if detail.get("errorCode"):
            return str(detail["errorCode"])
    return str(error.get("status") or "")


@plugin("firebase", default=True)
class FirebasePush(Push):
    """Firebase Cloud Messaging (HTTP v1), for Android, iOS and web apps."""

    def _account(self, ctx: Any) -> dict[str, Any]:
        ref = ctx.settings("notifications.push.firebase")
        raw = ctx.secret(ref) if ref else None
        if not raw:
            raise NotSetUp()
        try:
            account = json.loads(raw)
            for key in ("client_email", "private_key", "project_id"):
                if not account.get(key):
                    raise ValueError(key)
        except ValueError:
            log.warning("the Firebase service account secret is not a service account JSON file")
            raise NotSetUp() from None
        account.setdefault("token_uri", "https://oauth2.googleapis.com/token")
        return account

    def _token(self, account: dict[str, Any]) -> str:
        cache = registry.one("kernel.cache")
        key = f"notifications:firebase:{account['client_email']}"
        found = cache.get(key)
        if found:
            return found
        body = urllib.parse.urlencode({"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                                       "assertion": assertion(account, int(time.time()))}).encode()
        status, answer = _post(account["token_uri"], body, {"Content-Type": "application/x-www-form-urlencoded"})
        if status != 200 or not answer.get("access_token"):
            raise RuntimeError(f"Firebase refused the service account ({status})")
        cache.set(key, answer["access_token"], max(60, int(answer.get("expires_in", 3600)) - 300))
        return answer["access_token"]

    def send(self, ctx: Any, device: Device, message: PushMessage) -> None:
        account = self._account(ctx)
        body = {"message": {"token": device.token,
                            "notification": {"title": message.title, "body": message.body},
                            "data": dict(message.data)}}
        if message.data.get("link", "").startswith("https://"):
            body["message"]["webpush"] = {"fcm_options": {"link": message.data["link"]}}
        status, answer = _post(SEND.format(project=account["project_id"]), json.dumps(body).encode(),
                               {"Authorization": f"Bearer {self._token(account)}",
                                "Content-Type": "application/json"})
        if status == 200:
            return
        code = _error_code(answer)
        if code in GONE or (status == 400 and code == "INVALID_ARGUMENT" and "token" in json.dumps(answer).lower()):
            raise TokenGone()
        raise RuntimeError(f"Firebase did not take the message ({status} {code})")


@plugin("log", opt_in=True)
class LogPush(Push):
    """Writes each push to the log instead of sending it. For development."""

    def send(self, ctx: Any, device: Device, message: PushMessage) -> None:
        log.info("push to a %s install of %s: %s", device.platform, device.app or "any app", message.title)
