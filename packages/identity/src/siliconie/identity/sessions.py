"""Sessions and API keys, and the plug-ins that give the kernel its actors from them.

The kernel tries ``identity.session`` (``Authorization: Bearer <token>``) and ``identity.api_key``
(``Authorization: Key <key>``). The authorizer ``identity.assurance`` refuses a session weaker than the audience's
interface needs, and a service account outside its container.
"""
from __future__ import annotations

from datetime import timedelta
from typing import Any
from uuid import UUID

from django.utils import timezone

from siliconie.kernel import ActorRef, Decision, Unauthenticated, plugin
from siliconie.kernel.contracts import Authentication, Authorizer, Credentials

from .crypto import keyed_hash, new_token
from .models import ACTIVE, ApiKey, Person, Session

TOUCH_EVERY = timedelta(minutes=1)
KEY_PREFIX = "sk_"


def by_audience(ctx: Any, key: str, audience: str | None = None) -> Any:
    """A setting kept as a map from audience to value; a missing audience uses the ``member`` value."""
    values = ctx.settings(key) or {}
    audience = audience if audience is not None else (ctx.audience or "member")
    return values.get(audience, values.get("member"))


def _seconds(value: Any) -> int:
    from siliconie.kernel.settings import seconds

    return seconds(value)


def issue(ctx: Any, person: Person, methods: list[str], assurance: int) -> tuple[Session, str]:
    """A new session. The token is returned once and only its keyed hash is kept."""
    token = new_token()
    now = timezone.now()
    audience = ctx.audience or "member"
    session = Session.objects.create(
        person=person, token_hash=keyed_hash("session", token), audience=audience, assurance=assurance,
        methods=methods, created_at=now, last_seen_at=now,
        expires_at=now + timedelta(seconds=_seconds(by_audience(ctx, "identity.session.lifetime", audience))),
        idle_seconds=_seconds(by_audience(ctx, "identity.session.idle", audience)))
    return session, token


def end_sessions(person: Person | UUID, *, keep: UUID | None = None) -> int:
    rows = Session.objects.filter(person=person, ended_at__isnull=True)
    if keep is not None:
        rows = rows.exclude(id=keep)
    return rows.update(ended_at=timezone.now())


def session_of(actor: ActorRef) -> UUID | None:
    if actor.kind == "person" and actor.proof.startswith("session:"):
        return UUID(actor.proof.removeprefix("session:"))
    return None


def _bearer(credentials: Credentials, scheme: str) -> str | None:
    header = credentials.get("authorization")
    if not header.startswith(scheme + " "):
        return None
    return header[len(scheme) + 1:].strip()


@plugin("session")
class SessionAuthentication(Authentication):
    def authenticate(self, credentials: Credentials) -> ActorRef | None:
        token = _bearer(credentials, "Bearer")
        if token is None:
            return None
        now = timezone.now()
        session = (Session.objects.select_related("person")
                   .filter(token_hash=keyed_hash("session", token), ended_at__isnull=True).first())
        if (session is None or session.expires_at <= now
                or session.last_seen_at + timedelta(seconds=session.idle_seconds) <= now
                or session.person.status != ACTIVE):
            raise Unauthenticated(code="invalid_session")
        if now - session.last_seen_at >= TOUCH_EVERY:
            Session.objects.filter(id=session.id).update(last_seen_at=now)
        return ActorRef(session.person_id, "person", proof=f"session:{session.id}", assurance=session.assurance)


@plugin("api_key")
class ApiKeyAuthentication(Authentication):
    def authenticate(self, credentials: Credentials) -> ActorRef | None:
        key = _bearer(credentials, "Key")
        if key is None:
            return None
        now = timezone.now()
        found = (ApiKey.objects.select_related("service_account")
                 .filter(key_hash=keyed_hash("api_key", key), revoked_at__isnull=True).first())
        if found is None or found.expires_at <= now or found.service_account.disabled_at is not None:
            raise Unauthenticated(code="invalid_api_key")
        if found.last_used_at is None or now - found.last_used_at >= TOUCH_EVERY:
            ApiKey.objects.filter(id=found.id).update(last_used_at=now)
        return ActorRef(found.service_account_id, "service", proof=f"api_key:{found.id}", assurance=1)


def issue_key() -> tuple[str, str, str]:
    """``(key, prefix, hash)``: the key is shown once."""
    key = KEY_PREFIX + new_token()
    return key, key[:10], keyed_hash("api_key", key)


# Permissions a person needs to raise their assurance, so they are never refused for lacking it.
STEP_UP = frozenset({"identity.session.step_up", "identity.session.end"})

SECOND_FACTOR_REQUIRED = Decision(False, "this interface needs a second factor", code="second_factor_required")
OUTSIDE_CONTAINER = Decision(False, "a service account acts only in its container", code="other_container")


@plugin("assurance")
class AssuranceAuthorizer(Authorizer):
    """Refuses, whatever was granted: a session weaker than the interface's audience needs, and a service
    account outside the container it belongs to (or those below it). Otherwise it has no opinion."""

    def decide(self, ctx: Any, permission: str, resource: Any) -> Decision | None:
        actor = ctx.actor
        if actor.kind == "person" and ctx.audience and permission not in STEP_UP:
            needed = int(by_audience(ctx, "identity.assurance.minimum") or 1)
            if actor.assurance < needed:
                return SECOND_FACTOR_REQUIRED
        if actor.kind == "service":
            from .models import ServiceAccount

            home = ServiceAccount.objects.filter(id=actor.id).values_list("container_id", flat=True).first()
            if home is None or home not in ctx.container.path:
                return OUTSIDE_CONTAINER
        return None
