"""How a service account proves itself, and where its keys may act.

``Authorization: Key sk_...`` names a service account's API key. Other ``Key`` values (a person's ``pat_`` token)
are left to identity. A key acts only in its account's place and those below it, and only within its scopes."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import ActorRef, Credentials, Unauthenticated, plugin
from siliconie.kernel.contracts import Authentication, Authorizer, Decision

from ..domain.entities import SERVICE
from ..domain.rules import KEY_PREFIX, TOUCH_EVERY, in_scope
from .ports import digest, now, store

OUTSIDE_CONTAINER = Decision(False, "a key acts only in its container", code="other_container")
OUTSIDE_SCOPE = Decision(False, "this key was not given this permission", code="outside_scope")


def _key(credentials: Credentials) -> str | None:
    value = credentials.get("authorization") or ""
    scheme, _, rest = value.partition(" ")
    rest = rest.strip()
    return rest if scheme.lower() == "key" and rest.startswith(KEY_PREFIX) else None


@plugin("service_key")
class KeyAuthentication(Authentication):
    """``Authorization: Key sk_...``: a service account's API key."""

    def authenticate(self, credentials: Credentials) -> ActorRef | None:
        key = _key(credentials)
        if key is None:
            return None
        at, s = now(), store()
        found = s.keys.by_hash(digest(key))
        account = s.accounts.get(found.account_id) if found is not None else None
        if found is None or not found.usable(at) or account is None or not account.active:
            raise Unauthenticated(code="invalid_api_key")
        if found.last_used_at is None or at - found.last_used_at >= TOUCH_EVERY:
            s.keys.touch(found.id, at)
        return ActorRef(found.account_id, SERVICE, proof=f"api_key:{found.id}", assurance=1)


@plugin("service_key_reach")
class KeyAuthorizer(Authorizer):
    """Refuses, whatever was granted, a service account acting outside its place (and those below it), or beyond
    its key's scopes. Otherwise it has no opinion."""

    def decide(self, ctx: Any, permission: str, resource: Any) -> Decision | None:
        actor = ctx.actor
        if not actor.is_a(SERVICE):
            return None
        s = store()
        home = s.accounts.get(actor.id)
        if home is None or home.container_id not in ctx.container.path:
            return OUTSIDE_CONTAINER
        key_id = UUID(actor.proof.removeprefix("api_key:")) if actor.proof.startswith("api_key:") else None
        key = s.keys.get(key_id) if key_id else None
        if key is not None and not in_scope(permission, key.scopes):
            return OUTSIDE_SCOPE
        return None


PLUGINS = [KeyAuthentication, KeyAuthorizer]
