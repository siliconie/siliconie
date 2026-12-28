"""Signing in, signing up, recovering an account, stepping up and signing out. These operations name no audience,
so every interface offers them; all but step-up and sign-out are anonymous."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Limit, command, query

from ..application import oidc, signin

ADDRESS_LIMIT = (Limit(20, 60, per="address"),)
SLOW_LIMIT = (Limit(5, 300, per="address"),)


@dataclass
class SignInStart:
    identifier: str
    method: str = "password"


@command("identity.sign_in.start", permission="identity.sign_in", anonymous=True, limits=ADDRESS_LIMIT)
def sign_in_start(ctx: Context, data: SignInStart) -> dict[str, Any]:
    """Start signing in with an identifier and a first-factor method."""
    return signin.start(ctx, data.identifier, data.method)


@dataclass
class Prove:
    challenge: UUID
    proof: str


@command("identity.sign_in.prove", permission="identity.sign_in", anonymous=True, limits=ADDRESS_LIMIT)
def sign_in_prove(ctx: Context, data: Prove) -> dict[str, Any]:
    """Prove the challenge's current method. Answers with a session, or with the second factors still needed."""
    return signin.prove(ctx, data.challenge, data.proof)


@dataclass
class ChooseMethod:
    challenge: UUID
    method: str


@command("identity.sign_in.method", permission="identity.sign_in", anonymous=True, limits=ADDRESS_LIMIT)
def sign_in_method(ctx: Context, data: ChooseMethod) -> dict[str, Any]:
    """Choose which second factor to prove; a code method sends its code now."""
    return signin.choose_method(ctx, data.challenge, data.method)


@dataclass
class StepUp:
    method: str


@command("identity.session.step_up", permission="identity.session.step_up")
def step_up(ctx: Context, data: StepUp) -> dict[str, Any]:
    """Raise this session to two factors without signing in again; prove it with identity.sign_in.prove."""
    return signin.step_up(ctx, data.method)


@dataclass
class Confirm:
    method: str  # totp or recovery_code
    proof: str


@command("identity.session.confirm", permission="identity.session.step_up")
def confirm(ctx: Context, data: Confirm) -> dict[str, Any]:
    """Check a code from the authenticator app (or a recovery code) again for this session, without signing in
    again or changing the session: for an app that locks when it is left. At most five tries a quarter of an hour."""
    return signin.confirm(ctx, data.method, data.proof)


@command("identity.session.end", permission="identity.session.end")
def sign_out(ctx: Context) -> dict[str, Any]:
    """Sign out: end this session."""
    return signin.sign_out(ctx)


@dataclass
class SignUpStart:
    identifier: str
    display_name: str = ""


@command("identity.sign_up.start", permission="identity.sign_up", anonymous=True, limits=SLOW_LIMIT)
def sign_up_start(ctx: Context, data: SignUpStart) -> dict[str, Any]:
    """Start signing up: a code is sent to the identifier to prove it is yours."""
    return signin.sign_up_start(ctx, data.identifier, data.display_name)


@dataclass
class SignUpNow:
    identifier: str
    password: str
    display_name: str = ""


@command("identity.sign_up.register", permission="identity.sign_up", anonymous=True, limits=SLOW_LIMIT)
def sign_up_register(ctx: Context, data: SignUpNow) -> dict[str, Any]:
    """Sign up at once with a password, where no code is asked for. The address stays unverified until proved."""
    return signin.sign_up_now(ctx, data.identifier, data.display_name, data.password)


@query("identity.sign_up.options", permission="identity.sign_up", anonymous=True)
def sign_up_options(ctx: Context) -> dict[str, Any]:
    """Whether anyone can sign up here, and whether a code is sent to prove the address."""
    return signin.options(ctx)


@dataclass
class SignUpFinish:
    challenge: UUID
    code: str
    password: str


@command("identity.sign_up.finish", permission="identity.sign_up", anonymous=True, limits=SLOW_LIMIT)
def sign_up_finish(ctx: Context, data: SignUpFinish) -> dict[str, Any]:
    """Finish signing up with the code and a password. Answers with a session."""
    return signin.sign_up_finish(ctx, data.challenge, data.code, data.password)


@dataclass
class RecoveryStart:
    identifier: str


@command("identity.recovery.start", permission="identity.recovery", anonymous=True, limits=SLOW_LIMIT)
def recovery_start(ctx: Context, data: RecoveryStart) -> dict[str, Any]:
    """Start recovering an account: a code is sent to the identifier if it belongs to someone."""
    return signin.recovery_start(ctx, data.identifier)


@dataclass
class RecoveryFinish:
    challenge: UUID
    code: str
    password: str


@command("identity.recovery.finish", permission="identity.recovery", anonymous=True, limits=SLOW_LIMIT)
def recovery_finish(ctx: Context, data: RecoveryFinish) -> dict[str, Any]:
    """Set a new password with the code. Every session ends and every access token is revoked; second factors
    stay as they were."""
    return signin.recovery_finish(ctx, data.challenge, data.code, data.password)


@query("identity.oidc.providers", permission="identity.sign_in", anonymous=True)
def oidc_providers(ctx: Context) -> list[dict[str, Any]]:
    """The OpenID Connect providers people may sign in with here."""
    return oidc.offered(ctx)


@dataclass
class OidcStart:
    provider: str
    redirect_uri: str


@command("identity.oidc.start", permission="identity.sign_in", anonymous=True, limits=ADDRESS_LIMIT)
def oidc_start(ctx: Context, data: OidcStart) -> dict[str, Any]:
    """Start signing in with a provider: send the browser to the URL in the answer. The provider sends it back to
    ``redirect_uri`` with a ``state`` and a ``code`` for identity.oidc.finish."""
    return oidc.start(ctx, data.provider, data.redirect_uri)


@dataclass
class OidcFinish:
    state: str
    code: str


@command("identity.oidc.finish", permission="identity.sign_in", anonymous=True, limits=ADDRESS_LIMIT)
def oidc_finish(ctx: Context, data: OidcFinish) -> dict[str, Any]:
    """Finish signing in with a provider. Answers like identity.sign_in.prove."""
    return oidc.finish(ctx, data.state, data.code)


OPERATIONS = [sign_in_start, sign_in_prove, sign_in_method, step_up, confirm, sign_out, sign_up_start, sign_up_finish,
              sign_up_register, sign_up_options,
              recovery_start, recovery_finish, oidc_providers, oidc_start, oidc_finish]
