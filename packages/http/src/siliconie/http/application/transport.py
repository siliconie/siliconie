"""Run one HTTP call through the kernel pipeline and shape the answer.

The transport adds nothing to what an operation may do: it reads the call into a kernel ``Request``, and the
pipeline authenticates, authorizes and audits as it does for every channel. What it adds is the browser
session: with ``Siliconie-Session: cookie``, a session token an operation hands out is kept in an httpOnly
cookie instead of the body, and any call that uses that cookie must echo the CSRF cookie in a header.
"""
from __future__ import annotations

import json
import logging
import secrets
from dataclasses import dataclass
from typing import Any, Callable

from siliconie.kernel import Credentials, Forbidden, Invalid, KernelError, NotFound, Request, execute, new_id

from ..domain import protocol
from ..domain.protocol import Answer, Call, Cookie

log = logging.getLogger("siliconie.http")

# Operations that answer with a session ``token``, and operations that end the caller's session.
ISSUERS = frozenset({
    "identity.sign_in.start", "identity.sign_in.prove", "identity.sign_in.method", "identity.session.step_up",
    "identity.sign_up.finish", "identity.sign_up.register", "identity.recovery.finish", "identity.oidc.finish",
})
ENDERS = frozenset({"identity.session.end", "identity.sessions.end", "identity.me.close"})


@dataclass(frozen=True)
class Config:
    default_container: Callable[[], Any] | None = None
    languages: tuple[str, ...] = ("en",)
    default_language: str = "en"
    issuers: frozenset[str] = ISSUERS
    enders: frozenset[str] = ENDERS


def handle(call: Call, config: Config) -> Answer:
    request_id = new_id()
    locale = protocol.language(call.header("accept-language"), config.languages, config.default_language)
    used_cookie = False
    try:
        if call.method != "POST":
            return _error(405, "method_not_allowed", "Use POST.", request_id)
        if not protocol.well_formed(call.audience, call.operation):
            raise NotFound(code="unknown_operation")
        if call.content_type not in protocol.JSON_TYPES:
            raise Invalid(code="json_required")
        data = _body(call.body)

        values = {"user-agent": call.header("user-agent")}
        authorization = call.header("authorization")
        session = call.cookies.get(protocol.SESSION_COOKIE, "")
        if authorization:
            values["authorization"] = authorization
        elif session:
            if not protocol.same_secret(call.header(protocol.CSRF_HEADER), call.cookies.get(protocol.CSRF_COOKIE, "")):
                raise Forbidden(code="csrf_failed")
            values["authorization"] = f"Bearer {session}"
            used_cookie = True

        container = call.header(protocol.CONTAINER_HEADER) or None
        if container is None and config.default_container is not None:
            container = config.default_container()

        response = execute(Request(
            operation=call.operation, input=data, container=container,
            credentials=Credentials(values, call.address), channel="http", locale=locale,
            audience=call.audience, idempotency_key=call.header(protocol.IDEMPOTENCY_HEADER)[
                :protocol.IDEMPOTENCY_KEY_LENGTH],
            request_id=request_id))
    except KernelError as exc:
        answer = Answer(exc.status, exc.to_dict(request_id, locale))
        if used_cookie and exc.code == "invalid_session":
            answer.clear_cookies = [protocol.SESSION_COOKIE, protocol.CSRF_COOKIE]
        return answer
    except Exception:
        log.exception("operation %s failed (request %s)", call.operation, request_id)
        return _error(500, "internal", "Something went wrong.", request_id)

    answer = Answer(200, response.to_dict())
    if response.replayed:
        answer.headers[protocol.REPLAYED_HEADER] = "true"
    if call.wants_cookie:
        _keep_session(call, config, answer)
    return answer


def _body(raw: bytes) -> dict[str, Any]:
    if not raw.strip():
        return {}
    try:
        data = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        raise Invalid(code="invalid_json") from None
    if not isinstance(data, dict):
        raise Invalid(code="object_expected")
    return data


def _keep_session(call: Call, config: Config, answer: Answer) -> None:
    """Move a session token from the body into cookies, or clear them when the session ends."""
    data = answer.body.get("data")
    if call.operation in config.issuers and isinstance(data, dict) and data.get("token"):
        data = dict(data)
        token = data.pop("token")
        answer.body["data"] = data
        answer.set_cookies = [
            Cookie(protocol.SESSION_COOKIE, token, http_only=True),
            Cookie(protocol.CSRF_COOKIE, secrets.token_urlsafe(32), http_only=False),
        ]
    elif call.operation in config.enders:
        answer.clear_cookies = [protocol.SESSION_COOKIE, protocol.CSRF_COOKIE]


def _error(status: int, code: str, message: str, request_id: Any) -> Answer:
    return Answer(status, {"error": {"code": code, "status": status, "message": message,
                                     "request_id": str(request_id)}})
