"""Firebase's rules, free of the network and the framework: what a service account must hold, the token request
Google expects, the message Firebase takes, and which of its errors mean an app install is gone."""
from __future__ import annotations

import base64
import json
from collections.abc import Callable, Mapping
from typing import Any

SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
TOKEN_URI = "https://oauth2.googleapis.com/token"
GONE = frozenset({"UNREGISTERED", "NOT_FOUND"})


class NotAnAccount(ValueError):
    """The secret is not a Firebase service account file."""


def account(raw: str) -> dict[str, Any]:
    try:
        found = json.loads(raw)
    except ValueError:
        raise NotAnAccount() from None
    if not isinstance(found, dict) or not all(found.get(k) for k in ("client_email", "private_key", "project_id")):
        raise NotAnAccount()
    found.setdefault("token_uri", TOKEN_URI)
    return found


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def assertion(found: Mapping[str, Any], at: int, sign: Callable[[bytes], bytes]) -> str:
    """The signed JWT that asks Google for an access token for Firebase messaging. ``sign`` signs with the
    account's private key (RS256)."""
    header = {"alg": "RS256", "typ": "JWT"}
    if found.get("private_key_id"):
        header["kid"] = found["private_key_id"]
    claims = {"iss": found["client_email"], "scope": SCOPE, "aud": found["token_uri"], "iat": at, "exp": at + 3600}
    signing_input = f"{_b64(json.dumps(header).encode())}.{_b64(json.dumps(claims).encode())}"
    return f"{signing_input}.{_b64(sign(signing_input.encode()))}"


def message(token: str, title: str, body: str, data: Mapping[str, str]) -> dict[str, Any]:
    out: dict[str, Any] = {"message": {"token": token, "notification": {"title": title, "body": body[:500]},
                                       "data": {str(k): str(v) for k, v in data.items()}}}
    link = data.get("link", "")
    if link.startswith("https://"):
        out["message"]["webpush"] = {"fcm_options": {"link": link}}
    return out


def error_code(answer: Mapping[str, Any]) -> str:
    error = answer.get("error") or {}
    for detail in error.get("details") or []:
        if detail.get("errorCode"):
            return str(detail["errorCode"])
    return str(error.get("status") or "")


def gone(status: int, answer: Mapping[str, Any]) -> bool:
    """Whether Firebase says this install will never take a message again."""
    code = error_code(answer)
    return code in GONE or (status == 400 and code == "INVALID_ARGUMENT" and "token" in json.dumps(answer).lower())
