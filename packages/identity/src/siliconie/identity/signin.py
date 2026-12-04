"""Signing in, signing up, recovering an account, stepping up and signing out. These operations name no audience,
so every interface offers them; all but step-up and sign-out are anonymous.

Unknown identifiers get the same answers as known ones (guarantee I1): a challenge is always made, a code is
"sent", and a password is checked against a dummy hash.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from django.utils import timezone

from siliconie.kernel import Address, Context, Forbidden, Invalid, Limit, command
from siliconie.kernel.delivery import send

from . import challenges
from .authenticators import authenticator
from .crypto import keyed_hash, new_code, new_token, same
from .events import CredentialChanged, IdentifierVerified, PersonRegistered, SignedIn, SignedOut
from .identifiers import channel, deliverable, normalise
from .models import ACTIVE, Credential, Identifier, Person, Session
from .passwords import check_policy, hash_password
from .sessions import by_audience, end_sessions, issue, session_of

ADDRESS_LIMIT = (Limit(20, 60, per="address"),)
SLOW_LIMIT = (Limit(5, 300, per="address"),)


def _allowed(ctx: Context, factor: str) -> list[str]:
    return list(ctx.settings(f"identity.methods.{factor}") or [])


def second_factors(ctx: Context, person: Person, exclude: list[str] = ()) -> list[str]:
    """The second factors this person has enrolled and this container allows."""
    out = []
    for method in _allowed(ctx, "second"):
        a = authenticator(method)
        if a is not None and "second" in a.factors and method not in exclude and a.enrolled(person):
            out.append(method)
    return out


def _signed_in(ctx: Context, person: Person, methods: list[str]) -> dict[str, Any]:
    assurance = 2 if len(methods) >= 2 else 1
    session, token = issue(ctx, person, methods, assurance)
    ctx.changed("session", resource=person.id)
    ctx.emit(SignedIn(person=person.id, session=session.id, methods=tuple(methods), assurance=assurance))
    needed = int(by_audience(ctx, "identity.assurance.minimum") or 1)
    return {"status": "signed_in", "token": token, "session": session.id, "assurance": assurance,
            "expires_at": session.expires_at,
            "needs": "second_factor_enrollment" if assurance < needed else ""}


# Sign in ------------------------------------------------------------------------------------------------------

@dataclass
class SignInStart:
    identifier: str
    method: str = "password"


@command("identity.sign_in.start", permission="identity.sign_in", anonymous=True, limits=ADDRESS_LIMIT)
def sign_in_start(ctx: Context, data: SignInStart) -> dict[str, Any]:
    """Start signing in with an identifier and a first-factor method."""
    kind, value = normalise(data.identifier)
    a = authenticator(data.method)
    if a is None or "first" not in a.factors or data.method not in _allowed(ctx, "first"):
        raise Invalid(fields={"method": "not_offered"})
    if data.method in ("email_code", "sms_code"):
        if data.method != f"{'email' if kind == 'email' else 'sms'}_code":
            raise Invalid(fields={"method": "not_for_identifier"})
        deliverable(kind)
    challenges.throttle(ctx, value)
    found = Identifier.objects.select_related("person").filter(value=value, verified_at__isnull=False).first()
    ch = challenges.new(ctx, "sign_in", data.method, person=found.person if found else None, identifier=found)
    shown = a.begin(ctx, ch)
    return {"challenge": ch.id, "method": data.method, **shown}


@dataclass
class Prove:
    challenge: UUID
    proof: str


@command("identity.sign_in.prove", permission="identity.sign_in", anonymous=True, limits=ADDRESS_LIMIT)
def sign_in_prove(ctx: Context, data: Prove) -> dict[str, Any]:
    """Prove the challenge's current method. Answers with a session, or with the second factors still needed."""
    ch = challenges.load(data.challenge, {"sign_in", "step_up"})
    challenges.attempt(ctx, ch)
    a = authenticator(ch.method) if ch.method else None
    ok = a is not None and a.prove(ctx, ch, data.proof)
    person = ch.person
    if not ok or person is None or person.status != ACTIVE:
        raise challenges.failed()
    proved = [*ch.proved, ch.method]

    if ch.purpose == "step_up":
        session = ch.session
        if session is None or session.ended_at is not None or "second" not in a.factors:
            raise challenges.failed()
        challenges.used(ch)
        session.assurance, session.methods = 2, sorted(set(session.methods) | {ch.method})
        session.save(update_fields=["assurance", "methods"])
        ctx.changed("assurance", resource=person.id)
        return {"status": "signed_in", "session": session.id, "assurance": 2}

    if len(proved) == 1:
        # A second factor is asked for when the person enrolled one of their own (an authenticator app, say), or
        # when this interface needs two factors; then any second factor they have will do, a code included.
        remaining = second_factors(ctx, person, exclude=proved)
        own = [m for m in remaining if authenticator(m).factors == frozenset({"second"})]
        needed = int(by_audience(ctx, "identity.assurance.minimum") or 1)
        if own or (needed >= 2 and remaining):
            ch.proved, ch.method, ch.code_hash = proved, "", ""
            ch.save(update_fields=["proved", "method", "code_hash"])
            return {"status": "second_factor", "challenge": ch.id, "methods": remaining}
    challenges.used(ch)
    return _signed_in(ctx, person, proved)


@dataclass
class ChooseMethod:
    challenge: UUID
    method: str


@command("identity.sign_in.method", permission="identity.sign_in", anonymous=True, limits=ADDRESS_LIMIT)
def sign_in_method(ctx: Context, data: ChooseMethod) -> dict[str, Any]:
    """Choose which second factor to prove; a code method sends its code now."""
    ch = challenges.load(data.challenge, {"sign_in", "step_up"})
    if ch.person is None or (ch.purpose == "sign_in" and not ch.proved):
        raise Invalid(fields={"challenge": "invalid_or_expired"})
    if data.method not in second_factors(ctx, ch.person, exclude=ch.proved):
        raise Invalid(fields={"method": "not_offered"})
    ch.method = data.method
    ch.save(update_fields=["method"])
    return {"challenge": ch.id, "method": data.method, **authenticator(data.method).begin(ctx, ch)}


# Step up and sign out ------------------------------------------------------------------------------------------

@dataclass
class StepUp:
    method: str


@command("identity.session.step_up", permission="identity.session.step_up")
def step_up(ctx: Context, data: StepUp) -> dict[str, Any]:
    """Raise this session to two factors without signing in again; prove it with identity.sign_in.prove."""
    sid = session_of(ctx.actor)
    session = Session.objects.select_related("person").filter(id=sid, ended_at__isnull=True).first() if sid else None
    if session is None:
        raise Forbidden(code="session_required")
    if data.method not in second_factors(ctx, session.person, exclude=list(session.methods)):
        raise Invalid(fields={"method": "not_offered"})
    ch = challenges.new(ctx, "step_up", data.method, person=session.person, session=session)
    return {"challenge": ch.id, "method": data.method, **authenticator(data.method).begin(ctx, ch)}


@command("identity.session.end", permission="identity.session.end")
def sign_out(ctx: Context) -> dict[str, Any]:
    """Sign out: end this session."""
    sid = session_of(ctx.actor)
    if sid is None:
        raise Forbidden(code="session_required")
    Session.objects.filter(id=sid, ended_at__isnull=True).update(ended_at=timezone.now())
    ctx.emit(SignedOut(person=ctx.actor.id, session=sid))
    return {"status": "signed_out"}


# Sign up ------------------------------------------------------------------------------------------------------

@dataclass
class SignUpStart:
    identifier: str
    display_name: str = ""


def _send_code(ctx: Context, ch: Any, kind: str, value: str, deliver: bool,
               otherwise: str = "") -> dict[str, Any]:
    """Store a code's keyed hash and send the code, or, when ``deliver`` is false, send ``otherwise`` (or nothing)
    and keep a hash nobody can match. The answer is the same."""
    code = new_code()
    ch.code_hash = keyed_hash(f"code|{ch.id}", code if deliver else new_token())
    ch.save(update_fields=["code_hash"])
    to = Address(channel(kind), value)
    if deliver:
        send(ctx, to, "identity.code", {"code": code}, sensitive=True)
    elif otherwise:
        send(ctx, to, otherwise, {}, sensitive=True)
    return {"sent": channel(kind)}


@command("identity.sign_up.start", permission="identity.sign_up", anonymous=True, limits=SLOW_LIMIT)
def sign_up_start(ctx: Context, data: SignUpStart) -> dict[str, Any]:
    """Start signing up: a code is sent to the identifier to prove it is yours."""
    if not ctx.settings("identity.signup.open"):
        raise Forbidden(code="signup_closed")
    kind, value = normalise(data.identifier)
    deliverable(kind)
    if len(data.display_name) > 200:
        raise Invalid(fields={"display_name": "too_long"})
    challenges.throttle(ctx, value)
    taken = Identifier.objects.filter(value=value).exists()
    ch = challenges.new(ctx, "sign_up", f"{'email' if kind == 'email' else 'sms'}_code",
                        data={"kind": kind, "value": value, "display_name": data.display_name})
    return {"challenge": ch.id, **_send_code(ctx, ch, kind, value, not taken, "identity.already_registered")}


@dataclass
class SignUpFinish:
    challenge: UUID
    code: str
    password: str


@command("identity.sign_up.finish", permission="identity.sign_up", anonymous=True, limits=SLOW_LIMIT)
def sign_up_finish(ctx: Context, data: SignUpFinish) -> dict[str, Any]:
    ch = challenges.load(data.challenge, {"sign_up"})
    challenges.attempt(ctx, ch)
    if not same(keyed_hash(f"code|{ch.id}", data.code.strip()), ch.code_hash):
        raise challenges.failed()
    check_policy(ctx, data.password)
    kind, value = ch.data["kind"], ch.data["value"]
    if Identifier.objects.filter(value=value).exists():
        raise challenges.failed()
    now = timezone.now()
    person = Person.objects.create(display_name=ch.data.get("display_name", ""), locale=ctx.locale or "en",
                                   created_at=now)
    ident = Identifier.objects.create(person=person, kind=kind, value=value, verified_at=now, created_at=now)
    Credential.objects.create(person=person, method="password", data={"hash": hash_password(data.password)},
                              created_at=now)
    challenges.used(ch)
    ctx.emit(PersonRegistered(person=person.id))
    ctx.emit(IdentifierVerified(person=person.id, identifier=ident.id, kind=kind))
    return _signed_in(ctx, person, [ch.method])  # one factor: proving the identifier


# Recovery -----------------------------------------------------------------------------------------------------

@dataclass
class RecoveryStart:
    identifier: str


@command("identity.recovery.start", permission="identity.recovery", anonymous=True, limits=SLOW_LIMIT)
def recovery_start(ctx: Context, data: RecoveryStart) -> dict[str, Any]:
    """Start recovering an account: a code is sent to the identifier if it belongs to someone."""
    kind, value = normalise(data.identifier)
    deliverable(kind)
    challenges.throttle(ctx, value)
    found = Identifier.objects.select_related("person").filter(value=value, verified_at__isnull=False).first()
    method = "email_code" if kind == "email" else "sms_code"
    ch = challenges.new(ctx, "recovery", method, person=found.person if found else None, identifier=found)
    if found is None:
        return {"challenge": ch.id, **_send_code(ctx, ch, kind, value, False)}
    return {"challenge": ch.id, **authenticator(method).begin(ctx, ch)}


@dataclass
class RecoveryFinish:
    challenge: UUID
    code: str
    password: str


@command("identity.recovery.finish", permission="identity.recovery", anonymous=True, limits=SLOW_LIMIT)
def recovery_finish(ctx: Context, data: RecoveryFinish) -> dict[str, Any]:
    """Set a new password with the code. Every session ends; second factors stay as they were."""
    ch = challenges.load(data.challenge, {"recovery"})
    challenges.attempt(ctx, ch)
    person = ch.person
    a = authenticator(ch.method)
    if a is None or not a.prove(ctx, ch, data.code) or person is None or person.status != ACTIVE:
        raise challenges.failed()
    check_policy(ctx, data.password)
    Credential.objects.update_or_create(person=person, method="password",
                                        defaults={"data": {"hash": hash_password(data.password)},
                                                  "confirmed": True, "created_at": timezone.now()})
    end_sessions(person)
    challenges.used(ch)
    ctx.changed("password", resource=person.id)
    ctx.emit(CredentialChanged(person=person.id, method="password", change="reset"))
    return {"status": "recovered"}


OPERATIONS = [sign_in_start, sign_in_prove, sign_in_method, step_up, sign_out, sign_up_start, sign_up_finish,
              recovery_start, recovery_finish]
