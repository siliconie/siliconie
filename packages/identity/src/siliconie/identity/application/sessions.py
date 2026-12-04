"""Sessions and API keys, and the plug-ins that give the kernel its actors from them.

The kernel tries ``identity.session`` (``Authorization: Bearer <token>``) and ``identity.api_key``
(``Authorization: Key <key>``). The authorizer ``identity.assurance`` refuses a session weaker than the audience's
interface needs, and a service account outside its container.
"""
from __future__ import annotations

from datetime import timedelta
from typing import Any
from uuid import UUID

from siliconie.kernel import ActorRef, Decision, Unauthenticated, plugin
from siliconie.kernel.contracts import Authentication, Authorizer, Credentials
from siliconie.kernel.ids import new_id
from siliconie.kernel.settings import seconds

from ..domain.codes import KEY_PREFIX, TOKEN_PREFIX, new_key, new_token
from ..domain.entities import Session
from ..domain.rules import NEVER_WITH_A_TOKEN, TOUCH_EVERY, in_scope
from .ports import digest, now, store


def by_audience(ctx: Any, key: str, audience: str | None = None) -> Any:
    """A setting kept as a map from audience to value; a missing audience uses the ``member`` value."""
    values = ctx.settings(key) or {}
    audience = audience if audience is not None else (ctx.audience or "member")
    return values.get(audience, values.get("member"))


def needed_assurance(ctx: Any) -> int:
    return int(by_audience(ctx, "identity.assurance.minimum") or 1)


def issue(ctx: Any, person_id: UUID, methods: list[str], assurance: int) -> tuple[Session, str]:
    """A new session. The token is returned once and only its digest is kept."""
    token = new_token()
    at = now()
    audience = ctx.audience or "member"
    session = Session(
        id=new_id(), person_id=person_id, token_hash=digest("session", token), audience=audience,
        assurance=assurance, methods=methods, created_at=at, last_seen_at=at, device=ctx.user_agent[:200],
        address=ctx.address[:64],
        expires_at=at + timedelta(seconds=seconds(by_audience(ctx, "identity.session.lifetime", audience))),
        idle_seconds=seconds(by_audience(ctx, "identity.session.idle", audience)))
    store().sessions.add(session)
    return session, token


def end_sessions(person_id: UUID, *, keep: UUID | None = None) -> int:
    return store().sessions.end(person_id, now(), keep=keep)


def session_of(actor: ActorRef) -> UUID | None:
    if actor.kind == "person" and actor.proof.startswith("session:"):
        return UUID(actor.proof.removeprefix("session:"))
    return None


def issue_key(prefix: str = KEY_PREFIX) -> tuple[str, str, str]:
    """``(key, prefix, digest)`` for an API key or, with TOKEN_PREFIX, a personal token: the key is shown once."""
    key, shown = new_key(prefix)
    return key, shown, digest("api_key", key)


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
        at, s = now(), store()
        session = s.sessions.by_token(digest("session", token))
        person = s.people.get(session.person_id) if session is not None else None
        if session is None or not session.usable(at) or person is None or not person.active:
            raise Unauthenticated(code="invalid_session")
        if at - session.last_seen_at >= TOUCH_EVERY:
            s.sessions.touch(session.id, at)
        return ActorRef(session.person_id, "person", proof=f"session:{session.id}", assurance=session.assurance)


@plugin("api_key")
class ApiKeyAuthentication(Authentication):
    """``Authorization: Key sk_...`` for a service account's API key, ``Key pat_...`` for a person's token."""

    def authenticate(self, credentials: Credentials) -> ActorRef | None:
        key = _bearer(credentials, "Key")
        if key is None:
            return None
        if key.startswith(TOKEN_PREFIX):
            return self._token(key)
        at, s = now(), store()
        found = s.api_keys.by_hash(digest("api_key", key))
        account = s.service_accounts.get(found.service_account_id) if found is not None else None
        if found is None or not found.usable(at) or account is None or account.disabled_at is not None:
            raise Unauthenticated(code="invalid_api_key")
        if found.last_used_at is None or at - found.last_used_at >= TOUCH_EVERY:
            s.api_keys.touch(found.id, at)
        return ActorRef(found.service_account_id, "service", proof=f"api_key:{found.id}", assurance=1)

    def _token(self, key: str) -> ActorRef:
        at, s = now(), store()
        found = s.personal_tokens.by_hash(digest("api_key", key))
        person = s.people.get(found.person_id) if found is not None else None
        if found is None or not found.usable(at) or person is None or not person.active:
            raise Unauthenticated(code="invalid_api_key")
        if found.last_used_at is None or at - found.last_used_at >= TOUCH_EVERY:
            s.personal_tokens.touch(found.id, at)
        return ActorRef(found.person_id, "person", proof=f"token:{found.id}", assurance=1)


# Permissions a person needs to raise their assurance, so they are never refused for lacking it.
STEP_UP = frozenset({"identity.session.step_up", "identity.session.end"})

SECOND_FACTOR_REQUIRED = Decision(False, "this interface needs a second factor", code="second_factor_required")
OUTSIDE_CONTAINER = Decision(False, "a key acts only in its container", code="other_container")
OUTSIDE_SCOPE = Decision(False, "this key or token was not given this permission", code="outside_scope")
NOT_WITH_A_TOKEN = Decision(False, "this needs you signed in, not a token", code="session_required")


def _proved_by(actor: ActorRef, kind: str) -> UUID | None:
    return UUID(actor.proof.removeprefix(kind + ":")) if actor.proof.startswith(kind + ":") else None


@plugin("assurance")
class AssuranceAuthorizer(Authorizer):
    """Refuses, whatever was granted: a session weaker than the interface's audience needs; a key or token used
    outside its container (or those below it) or beyond its scopes; and a token used for what needs the person
    signed in. Otherwise it has no opinion."""

    def decide(self, ctx: Any, permission: str, resource: Any) -> Decision | None:
        actor, s = ctx.actor, store()
        if actor.kind == "person" and ctx.audience and permission not in STEP_UP:
            if actor.assurance < needed_assurance(ctx):
                return SECOND_FACTOR_REQUIRED
        if actor.kind == "service":
            home = s.service_accounts.get(actor.id)
            if home is None or home.container_id not in ctx.container.path:
                return OUTSIDE_CONTAINER
            key_id = _proved_by(actor, "api_key")
            key = s.api_keys.get(key_id) if key_id else None
            if key is not None and not in_scope(permission, key.scopes):
                return OUTSIDE_SCOPE
        token_id = _proved_by(actor, "token") if actor.kind == "person" else None
        if token_id is not None:
            if permission in NEVER_WITH_A_TOKEN:
                return NOT_WITH_A_TOKEN
            token = s.personal_tokens.get(token_id)
            if token is None or not in_scope(permission, token.scopes):
                return OUTSIDE_SCOPE
            if token.container_id is not None and token.container_id not in ctx.container.path:
                return OUTSIDE_CONTAINER
        return None


PLUGINS = [SessionAuthentication, ApiKeyAuthentication, AssuranceAuthorizer]
