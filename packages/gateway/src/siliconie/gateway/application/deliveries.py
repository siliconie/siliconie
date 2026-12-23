"""Telling clients what became of their transactions.

When a gateway payment succeeds or fails, a delivery is made and sent by the job ``gateway.delivery.send``: a POST
of JSON to the place's ``gateway.callback_url``, signed with the secret ``gateway.signing_secret`` names (see
``rules.signature``). A client that does not answer 2xx is asked again later, up to ``rules.MOST_ATTEMPTS`` times;
an administrator can send a delivery again.
"""
from __future__ import annotations

import json
import logging
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, NotFound, jobs, new_id, on

from ..domain import rules
from ..domain.entities import DELIVERED, FAILED, PENDING, SKIPPED, Delivery
from . import transactions
from .ports import now, sender, store

log = logging.getLogger("siliconie.gateway")

SEND = "gateway.delivery.send"
URL, SECRET, ALLOW_HTTP, TIMEOUT = ("gateway.callback_url", "gateway.signing_secret", "gateway.allow_http",
                                    "gateway.timeout")
TEST_URL = "gateway.test_callback_url"


def _transaction_of(event: Any):
    s = store()
    found = s.transactions.by_payment(event.payment)
    if found is None and event.purpose == transactions.PURPOSE and event.reference:
        try:
            found = s.transactions.get(UUID(event.reference))
        except ValueError:
            found = None
    return found


def _queue(ctx: Context, event: Any, name: str) -> None:
    t = _transaction_of(event)
    if t is None:
        return
    d = Delivery(id=new_id(), container_id=t.container_id, transaction_id=t.id, event=name, created_at=now(),
                 next_at=now())
    store().deliveries.add(d)
    jobs.schedule(SEND, {"id": str(d.id)}, container=d.container_id, key=f"gateway:delivery:{d.id}:0")


@on("payments.payment.succeeded")
def payment_succeeded(ctx: Context, event: Any) -> None:
    _queue(ctx, event, "payment.succeeded")


@on("payments.payment.failed")
def payment_failed(ctx: Context, event: Any) -> None:
    _queue(ctx, event, "payment.failed")


LISTENERS = [payment_succeeded, payment_failed]


def _plain(value: Any) -> str:
    return value.isoformat() if hasattr(value, "isoformat") else str(value)


def body(ctx: Context, d: Delivery, shape) -> bytes:
    t = transactions.get(ctx, d.transaction_id)
    return json.dumps({"id": d.id, "event": d.event, "created_at": d.created_at, "test": t.test,
                       "transaction": shape(*transactions.view(ctx, t))}, default=_plain,
                      separators=(",", ":")).encode()


def send(ctx: Context, delivery_id: UUID, shape) -> Delivery:
    """One attempt. A failed one is tried again later, until it has been tried ``MOST_ATTEMPTS`` times."""
    s = store()
    d = s.deliveries.get(delivery_id)
    if d is None or d.container_id != ctx.container.id or d.status != PENDING:
        return d
    t = s.transactions.get(d.transaction_id)
    url = str((ctx.settings(TEST_URL) if t is not None and t.test else "") or ctx.settings(URL) or "")
    if not url:
        d.status, d.last_error = SKIPPED, "no callback URL is set"
        s.deliveries.save(d)
        return d
    ref = ctx.settings(SECRET)
    secret = str(ctx.secret(ref) or "") if ref else ""
    payload = body(ctx, d, shape)
    headers = {"Content-Type": "application/json", rules.EVENT_HEADER: d.event,
               "User-Agent": "Siliconie-Gateway/1"}
    if secret:
        headers[rules.SIGNATURE_HEADER] = rules.signature(secret, int(now().timestamp()), payload)
    try:
        url = rules.callback_url(url, allow_http=bool(ctx.settings(ALLOW_HTTP)))
        answer = sender().post(url, payload, headers, float(ctx.settings(TIMEOUT) or 10))
    except rules.Rejected:
        answer = None
        d.last_status, d.last_error = None, "the callback URL is not https"
    d.attempts += 1
    if answer is not None:
        d.last_status, d.last_error = answer.status, answer.error[:200]
    if answer is not None and rules.answered(answer.status):
        d.status, d.delivered_at, d.next_at = DELIVERED, now(), None
    elif d.attempts >= rules.MOST_ATTEMPTS:
        d.status, d.next_at = FAILED, None
        log.warning("gateway delivery %s gave up after %s attempts", d.id, d.attempts)
    else:
        d.next_at = now() + rules.wait_before(d.attempts)
        jobs.schedule(SEND, {"id": str(d.id)}, container=d.container_id, at=d.next_at,
                      key=f"gateway:delivery:{d.id}:{d.attempts}")
    s.deliveries.save(d)
    return d


def resend(ctx: Context, delivery_id: UUID) -> Delivery:
    """Send a delivery that failed or was skipped again, from its first attempt."""
    s = store()
    d = s.deliveries.get(delivery_id)
    if d is None or d.container_id != ctx.container.id:
        raise NotFound(code="delivery_not_found")
    if d.status == PENDING:
        raise Conflict(code="delivery_pending")
    d.status, d.attempts, d.next_at, d.delivered_at = PENDING, 0, now(), None
    s.deliveries.save(d)
    jobs.schedule(SEND, {"id": str(d.id)}, container=d.container_id, key=f"gateway:delivery:{d.id}:again:{new_id()}")
    return d


def page(ctx: Context, before: str | None, limit: int, status: str | None = None) -> list[Delivery]:
    return store().deliveries.page(ctx.container.id, before, limit, status=status)


# The signing secret. Owners make it here, so they need no one else to set it; it is shown once.

DEFAULT_SECRET = "secret://gateway/signing_secret"


def _secret_name(ctx: Context) -> str:
    from siliconie.kernel.vault import secret_name

    return secret_name(str(ctx.settings(SECRET) or DEFAULT_SECRET))


def make_secret(ctx: Context) -> dict[str, Any]:
    """A new secret to sign this place's callbacks with, replacing any before. Answered here only."""
    import secrets

    from siliconie.kernel import registry

    value = "whsec_" + secrets.token_urlsafe(32)
    info = registry.one("kernel.secret_store").put(ctx.container.id, _secret_name(ctx), value,
                                                   ctx.actor.id if ctx.actor.is_a("person") else None)
    return {"secret": value, "updated_at": info.updated_at}


def secret_state(ctx: Context) -> dict[str, Any]:
    """Whether callbacks here are signed, and when this place last made its own secret."""
    from siliconie.kernel import registry

    name = _secret_name(ctx)
    own = [i for i in registry.one("kernel.secret_store").list(ctx.container.id) if i.name == name]
    return {"set": bool(ctx.secret(str(ctx.settings(SECRET) or DEFAULT_SECRET))),
            "updated_at": own[0].updated_at if own else None}
