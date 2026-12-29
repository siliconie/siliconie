"""A person's own account, offered in the ``member`` interface. Every operation acts on the signed-in person; none
takes another person's id."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import account, oidc, profiles, tokens

MEMBER = ["member"]


@query("identity.me.show", permission="identity.me.read", audiences=MEMBER)
def show_me(ctx: Context) -> dict[str, Any]:
    """Your profile, identifiers and sign-in methods, with this session's assurance (1 or 2 factors) and the
    assurance this interface needs: below it, only stepping up and setting up a second factor are allowed."""
    from ..application import security
    from ..application.sessions import needed_assurance

    person = account.me(ctx)
    return {**account.profile(person), "assurance": ctx.actor.assurance, "needed": needed_assurance(ctx),
            "security": security.view(ctx, person.id)}


@dataclass
class UpdateMe:
    display_name: str | None = None
    locale: str | None = None
    time_zone: str | None = None
    handle: str | None = None


@command("identity.me.update", permission="identity.me.update", audiences=MEMBER)
def update_me(ctx: Context, data: UpdateMe) -> dict[str, Any]:
    """Change your name, language, time zone or handle. An empty handle takes yours away."""
    return account.profile(account.update(ctx, display_name=data.display_name, locale=data.locale,
                                          time_zone=data.time_zone, handle=data.handle))


@dataclass
class Avatar:
    file: UUID | None = None


@command("identity.me.avatar", permission="identity.me.update", audiences=MEMBER)
def set_avatar(ctx: Context, data: Avatar) -> dict[str, Any]:
    """Set your picture to a stored file, or clear it."""
    return account.profile(account.set_avatar(ctx, data.file))


@dataclass
class Handle:
    handle: str


@query("identity.handle.available", permission="identity.me.read", audiences=MEMBER)
def handle_available(ctx: Context, data: Handle) -> dict[str, Any]:
    """Whether a handle is free to take."""
    return {"handle": profiles.parse_handle(data.handle), "available": profiles.available(data.handle)}


@dataclass
class NewIdentifier:
    identifier: str


@command("identity.identifier.add", permission="identity.me.update", audiences=MEMBER)
def add_identifier(ctx: Context, data: NewIdentifier) -> dict[str, Any]:
    """Add an email address or phone number; it is usable once verified with the code sent to it."""
    return account.add_identifier(ctx, data.identifier)


@dataclass
class VerifyIdentifier:
    challenge: UUID
    code: str


@command("identity.identifier.verify", permission="identity.me.update", audiences=MEMBER)
def verify_identifier(ctx: Context, data: VerifyIdentifier) -> dict[str, Any]:
    """Verify an identifier you added, with the code sent to it."""
    ident = account.verify_identifier(ctx, data.challenge, data.code)
    return {"id": ident.id, "kind": ident.kind, "value": ident.value, "verified": True}


@dataclass
class IdentifierId:
    id: UUID


@command("identity.identifier.remove", permission="identity.me.update", audiences=MEMBER)
def remove_identifier(ctx: Context, data: IdentifierId) -> dict[str, Any]:
    """Remove an identifier. Your last verified one stays."""
    account.remove_identifier(ctx, data.id)
    return {"removed": data.id}


@dataclass
class ChangePassword:
    new_password: str
    current_password: str = ""


@command("identity.password.change", permission="identity.me.factors", audiences=MEMBER)
def change_password(ctx: Context, data: ChangePassword) -> dict[str, Any]:
    """Set or change the password. Every other session ends."""
    account.change_password(ctx, data.new_password, data.current_password)
    return {"status": "changed"}


@dataclass
class Method:
    method: str


@command("identity.second_factor.enroll", permission="identity.me.factors", audiences=MEMBER)
def enroll(ctx: Context, data: Method) -> dict[str, Any]:
    """Start adding an authenticator app. The secret is shown here once; confirm it with a code."""
    return account.enroll(ctx, data.method)


@dataclass
class Confirm:
    method: str
    code: str


@command("identity.second_factor.confirm", permission="identity.me.factors", audiences=MEMBER)
def confirm(ctx: Context, data: Confirm) -> dict[str, Any]:
    """Confirm an authenticator app with a code from it. Recovery codes are issued the first time, shown once."""
    return account.confirm(ctx, data.method, data.code)


@command("identity.second_factor.remove", permission="identity.me.factors", audiences=MEMBER)
def remove_factor(ctx: Context, data: Method) -> dict[str, Any]:
    """Remove a second factor. Only a session that proved two factors may do it."""
    account.remove_factor(ctx, data.method)
    return {"removed": data.method}


@command("identity.recovery_codes.renew", permission="identity.me.factors", audiences=MEMBER)
def renew_recovery_codes(ctx: Context) -> dict[str, Any]:
    """Replace the recovery codes; the new ones are shown once."""
    return {"recovery_codes": account.renew_recovery_codes(ctx)}


@dataclass
class LinkStart:
    provider: str
    redirect_uri: str


@command("identity.oidc.link", permission="identity.me.factors", audiences=MEMBER)
def link_start(ctx: Context, data: LinkStart) -> dict[str, Any]:
    """Start linking an account at a provider, so you can sign in with it. Finish with identity.oidc.link.finish."""
    return oidc.start(ctx, data.provider, data.redirect_uri, person=account.me(ctx).id)


@dataclass
class LinkFinish:
    state: str
    code: str


@command("identity.oidc.link.finish", permission="identity.me.factors", audiences=MEMBER)
def link_finish(ctx: Context, data: LinkFinish) -> dict[str, Any]:
    """Finish linking an account at a provider."""
    return _link(oidc.finish_link(ctx, account.me(ctx), data.state, data.code))


def _link(k: Any) -> dict[str, Any]:
    return {"id": k.id, "provider": k.provider, "created_at": k.created_at, "last_used_at": k.last_used_at}


@query("identity.oidc.links", permission="identity.me.read", audiences=MEMBER)
def links(ctx: Context) -> list[dict[str, Any]]:
    """The provider accounts you can sign in with."""
    return [_link(k) for k in oidc.links(account.me(ctx))]


@dataclass
class LinkId:
    id: UUID


@command("identity.oidc.unlink", permission="identity.me.factors", audiences=MEMBER)
def unlink(ctx: Context, data: LinkId) -> dict[str, Any]:
    """Stop signing in with a provider account. Your last way in stays."""
    oidc.unlink(ctx, account.me(ctx), data.id)
    return {"removed": data.id}


@dataclass
class NewToken:
    scopes: list[str]
    label: str = ""
    days: int = 30
    container: UUID | None = None


@command("identity.personal_token.issue", permission="identity.me.tokens", audiences=MEMBER)
def issue_token(ctx: Context, data: NewToken) -> dict[str, Any]:
    """Make an access token for a script or tool. It acts as you, only within its scopes (and, if given, one
    container), and never changes how you sign in. The token is shown here once."""
    token, key = tokens.issue(ctx, account.me(ctx), label=data.label, scopes=data.scopes, days=data.days,
                              container=data.container)
    return {"id": token.id, "token": key, "prefix": token.prefix, "scopes": token.scopes,
            "expires_at": token.expires_at}


@query("identity.personal_token.list", permission="identity.me.tokens", audiences=MEMBER)
def list_tokens(ctx: Context) -> list[dict[str, Any]]:
    """Your access tokens. The tokens themselves are never shown again."""
    return [{"id": t.id, "prefix": t.prefix, "label": t.label, "scopes": t.scopes, "container": t.container_id,
             "created_at": t.created_at, "expires_at": t.expires_at, "revoked": t.revoked_at is not None,
             "last_used_at": t.last_used_at} for t in tokens.of(account.me(ctx))]


@dataclass
class TokenId:
    id: UUID


@command("identity.personal_token.revoke", permission="identity.me.tokens", audiences=MEMBER)
def revoke_token(ctx: Context, data: TokenId) -> dict[str, Any]:
    """Revoke one of your access tokens."""
    return {"revoked": tokens.revoke(ctx, account.me(ctx), data.id).id}


@query("identity.sessions.list", permission="identity.me.sessions", audiences=MEMBER)
def list_sessions(ctx: Context) -> list[dict[str, Any]]:
    """Your sessions that are still open, newest first."""
    return account.sessions(ctx)


@dataclass
class SessionId:
    id: UUID


@command("identity.sessions.end", permission="identity.me.sessions", audiences=MEMBER)
def end_session(ctx: Context, data: SessionId) -> dict[str, Any]:
    """End one of your sessions."""
    account.end_session(ctx, data.id)
    return {"ended": data.id}


@command("identity.account.close", permission="identity.me.close", audiences=MEMBER)
def close_account(ctx: Context) -> dict[str, Any]:
    """Close your account for good."""
    account.close_account(ctx)
    return {"status": "closed"}


OPERATIONS = [show_me, update_me, set_avatar, handle_available, add_identifier, verify_identifier, remove_identifier,
              change_password, enroll, confirm, remove_factor, renew_recovery_codes, link_start, link_finish, links,
              unlink, issue_token, list_tokens, revoke_token, list_sessions, end_session, close_account]
