"""Signing in, signing up, recovering an account, stepping up and signing out.

Unknown identifiers get the same answers as known ones (guarantee I1): a challenge is always made, a code is
"sent", and a password is checked against a dummy hash.
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Forbidden, Invalid
from siliconie.kernel.ids import new_id

from ..domain import rules
from ..domain.entities import Challenge, Credential, Identifier, Person, Session
from ..domain.identifiers import code_method
from . import challenges
from .authenticators import authenticator
from .events import CredentialChanged, IdentifierVerified, PersonRegistered, SignedIn, SignedOut
from .identifiers import deliverable, parse
from .passwords import check_policy, hash_password
from .ports import as_invalid, now, store
from .sessions import end_sessions, issue, needed_assurance, session_of


def allowed(ctx: Context, factor: str) -> list[str]:
    return list(ctx.settings(f"identity.methods.{factor}") or [])


def second_factors(ctx: Context, person: Person, exclude: list[str] = ()) -> list[str]:
    """The second factors this person has enrolled and this container allows."""
    out = []
    for method in allowed(ctx, rules.SECOND):
        a = authenticator(method)
        if a is not None and rules.SECOND in a.factors and method not in exclude and a.enrolled(person):
            out.append(method)
    return out


def signed_in(ctx: Context, person: Person, methods: list[str]) -> dict[str, Any]:
    assurance = rules.assurance_of(methods)
    session, token = issue(ctx, person.id, methods, assurance)
    ctx.changed("session", resource=person.id)
    ctx.emit(SignedIn(person=person.id, session=session.id, methods=tuple(methods), assurance=assurance))
    return {"status": "signed_in", "token": token, "session": session.id, "assurance": assurance,
            "expires_at": session.expires_at,
            "needs": "second_factor_enrollment" if assurance < needed_assurance(ctx) else ""}


def _person(person_id: UUID | None) -> Person | None:
    return store().people.get(person_id) if person_id else None


# Sign in ------------------------------------------------------------------------------------------------------

def start(ctx: Context, identifier: str, method: str) -> dict[str, Any]:
    kind, value = parse(identifier)
    a = authenticator(method)
    if a is None or rules.FIRST not in a.factors or method not in allowed(ctx, rules.FIRST):
        raise Invalid(fields={"method": "not_offered"})
    if method in ("email_code", "sms_code"):
        if method != code_method(kind):
            raise Invalid(fields={"method": "not_for_identifier"})
        deliverable(kind)
    challenges.throttle(ctx, value)
    # A password proves the person, not the address, so it also signs in with an address not yet verified.
    found = store().identifiers.find(value, verified=method != "password")
    ch = challenges.new(ctx, "sign_in", method, person=found.person_id if found else None,
                        identifier=found.id if found else None)
    return {"challenge": ch.id, "method": method, **a.begin(ctx, ch)}


def prove(ctx: Context, challenge: UUID, proof: str) -> dict[str, Any]:
    ch = challenges.load(challenge, {"sign_in", "step_up"})
    challenges.attempt(ctx, ch)
    a = authenticator(ch.method) if ch.method else None
    ok = a is not None and a.prove(ctx, ch, proof)
    person = _person(ch.person_id)
    if not ok or person is None or not person.active:
        raise challenges.failed()
    proved = [*ch.proved, ch.method]

    if ch.purpose == "step_up":
        session = store().sessions.get(ch.session_id) if ch.session_id else None
        if session is None or rules.SECOND not in a.factors:
            raise challenges.failed()
        challenges.used(ch)
        session.assurance, session.methods = 2, sorted(set(session.methods) | {ch.method})
        store().sessions.save(session)
        ctx.changed("assurance", resource=person.id)
        return {"status": "signed_in", "session": session.id, "assurance": 2}

    return after_factor(ctx, ch, person, proved)


def after_factor(ctx: Context, ch: Challenge, person: Person, proved: list[str]) -> dict[str, Any]:
    """After a factor is proved: ask for a second when one is due, or sign in."""
    if len(proved) == 1:
        remaining = second_factors(ctx, person, exclude=proved)
        own = [m for m in remaining if authenticator(m).factors == frozenset({rules.SECOND})]
        from .security import wants_two_step

        if rules.asks_second_factor(own, remaining, needed_assurance(ctx), wants_two_step(ctx, person.id)):
            ch.purpose, ch.proved, ch.method, ch.code_hash = "sign_in", proved, "", ""
            store().challenges.save(ch)
            return {"status": "second_factor", "challenge": ch.id, "methods": remaining}
    challenges.used(ch)
    return signed_in(ctx, person, proved)


def choose_method(ctx: Context, challenge: UUID, method: str) -> dict[str, Any]:
    ch = challenges.load(challenge, {"sign_in", "step_up"})
    person = _person(ch.person_id)
    if person is None or (ch.purpose == "sign_in" and not ch.proved):
        raise Invalid(fields={"challenge": "invalid_or_expired"})
    if method not in second_factors(ctx, person, exclude=ch.proved):
        raise Invalid(fields={"method": "not_offered"})
    ch.method = method
    store().challenges.save(ch)
    return {"challenge": ch.id, "method": method, **authenticator(method).begin(ctx, ch)}


# Step up and sign out ------------------------------------------------------------------------------------------

def _current_session(ctx: Context) -> Session:
    sid = session_of(ctx.actor)
    session = store().sessions.get(sid) if sid else None
    if session is None:
        raise Forbidden(code="session_required")
    return session


def step_up(ctx: Context, method: str) -> dict[str, Any]:
    session = _current_session(ctx)
    person = _person(session.person_id)
    if method not in second_factors(ctx, person, exclude=list(session.methods)):
        raise Invalid(fields={"method": "not_offered"})
    ch = challenges.new(ctx, "step_up", method, person=person.id, session=session.id)
    return {"challenge": ch.id, "method": method, **authenticator(method).begin(ctx, ch)}


# What a session may check again without signing in: codes the person has on hand, no message sent.
CONFIRMABLE = ("totp", "recovery_code")
CONFIRM_TRIES, CONFIRM_WINDOW = 5, 900


def confirm(ctx: Context, method: str, proof: str) -> dict[str, Any]:
    """Check one of this person's second factors again for this session, changing nothing else: for an app that
    locks when it is left and opens again on a code. At most five tries a quarter of an hour per session; a
    recovery code used here is used up, as anywhere."""
    from siliconie.kernel import Limited
    from siliconie.kernel.contracts import registry

    session = _current_session(ctx)
    person = _person(session.person_id)
    if person is None or method not in CONFIRMABLE or method not in second_factors(ctx, person):
        raise Invalid(fields={"method": "not_offered"})
    if not registry.one("kernel.rate_limiter").hit(f"identity.confirm|{session.id}", CONFIRM_TRIES,
                                                   CONFIRM_WINDOW):
        raise Limited(code="too_many_attempts")
    ch = challenges.new(ctx, "confirm", method, person=person.id, session=session.id)
    if not authenticator(method).prove(ctx, ch, proof):
        raise challenges.failed()
    challenges.used(ch)
    return {"status": "confirmed", "method": method}


def sign_out(ctx: Context) -> dict[str, Any]:
    sid = session_of(ctx.actor)
    if sid is None:
        raise Forbidden(code="session_required")
    store().sessions.end(ctx.actor.id, now(), only=sid)
    ctx.emit(SignedOut(person=ctx.actor.id, session=sid))
    return {"status": "signed_out"}


# Sign up ------------------------------------------------------------------------------------------------------

def sign_up_start(ctx: Context, identifier: str, display_name: str) -> dict[str, Any]:
    if not ctx.settings("identity.signup.open"):
        raise Forbidden(code="signup_closed")
    kind, value = parse(identifier)
    deliverable(kind)
    with as_invalid():
        display_name = rules.check_display_name(display_name)
    challenges.throttle(ctx, value)
    taken = store().identifiers.find(value, verified=True) is not None
    ch = challenges.new(ctx, "sign_up", code_method(kind),
                        data={"kind": kind, "value": value, "display_name": display_name})
    return {"challenge": ch.id,
            **challenges.send_code(ctx, ch, kind, value, not taken, "identity.already_registered")}


def needs_code(ctx: Context) -> bool:
    """Whether new people must prove their email address or phone number with a code to sign up."""
    return bool(ctx.settings("identity.signup.verify"))


def options(ctx: Context) -> dict[str, Any]:
    return {"open": bool(ctx.settings("identity.signup.open")), "needs_code": needs_code(ctx)}


def release(value: str) -> None:
    """Free an address someone claimed without proving it, once its true owner proves it."""
    s = store()
    found = s.identifiers.find(value)
    if found is not None and not found.verified:
        s.identifiers.remove(found.id)


def register(ctx: Context, kind: str | None, value: str | None, display_name: str, *,
             password: str | None = None, locale: str = "en",
             verified: bool = True) -> tuple[Person, Identifier | None]:
    """A new person with, if given, one identifier (verified unless said otherwise) and a password."""
    at, s = now(), store()
    person = Person(id=new_id(), display_name=display_name[:200], locale=locale, created_at=at)
    s.people.add(person)
    ctx.emit(PersonRegistered(person=person.id))
    ident = None
    if value is not None:
        ident = Identifier(id=new_id(), person_id=person.id, kind=kind, value=value,
                           verified_at=at if verified else None, created_at=at)
        s.identifiers.add(ident)
        if verified:
            ctx.emit(IdentifierVerified(person=person.id, identifier=ident.id, kind=kind))
    if password is not None:
        s.credentials.put(Credential(id=new_id(), person_id=person.id, method="password", created_at=at,
                                     data={"hash": hash_password(password)}))
    return person, ident


def sign_up_finish(ctx: Context, challenge: UUID, code: str, password: str) -> dict[str, Any]:
    ch = challenges.load(challenge, {"sign_up"})
    challenges.attempt(ctx, ch)
    if not challenges.code_matches(ch, code):
        raise challenges.failed()
    check_policy(ctx, password)
    kind, value = ch.data["kind"], ch.data["value"]
    release(value)
    if store().identifiers.find(value) is not None:
        raise challenges.failed()
    person, _ident = register(ctx, kind, value, ch.data.get("display_name", ""), password=password,
                              locale=ctx.locale or "en")
    challenges.used(ch)
    return signed_in(ctx, person, [ch.method])  # one factor: proving the identifier


def sign_up_now(ctx: Context, identifier: str, display_name: str, password: str) -> dict[str, Any]:
    """Sign up without a code, where codes are not asked for: the address stays unverified until proved.

    Unlike signing up with a code, this says when the address is taken: there is no code to hide it behind.
    """
    if not ctx.settings("identity.signup.open"):
        raise Forbidden(code="signup_closed")
    if needs_code(ctx):
        raise Forbidden(code="code_needed")
    kind, value = parse(identifier)
    with as_invalid():
        display_name = rules.check_display_name(display_name)
    challenges.throttle(ctx, value)
    check_policy(ctx, password)
    if store().identifiers.find(value) is not None:
        raise Invalid(fields={"identifier": "taken"})
    person, _ident = register(ctx, kind, value, display_name, password=password, locale=ctx.locale or "en",
                              verified=False)
    return signed_in(ctx, person, ["password"])


# Recovery -----------------------------------------------------------------------------------------------------

def recovery_start(ctx: Context, identifier: str) -> dict[str, Any]:
    kind, value = parse(identifier)
    deliverable(kind)
    challenges.throttle(ctx, value)
    found = store().identifiers.find(value, verified=True)
    method = code_method(kind)
    ch = challenges.new(ctx, "recovery", method, person=found.person_id if found else None,
                        identifier=found.id if found else None)
    if found is None:
        return {"challenge": ch.id, **challenges.send_code(ctx, ch, kind, value, False)}
    return {"challenge": ch.id, **authenticator(method).begin(ctx, ch)}


def set_password(person_id: UUID, password: str) -> None:
    store().credentials.put(Credential(id=new_id(), person_id=person_id, method="password", created_at=now(),
                                       data={"hash": hash_password(password)}))


def recovery_finish(ctx: Context, challenge: UUID, code: str, password: str) -> dict[str, Any]:
    ch = challenges.load(challenge, {"recovery"})
    challenges.attempt(ctx, ch)
    person = _person(ch.person_id)
    a = authenticator(ch.method)
    if a is None or not a.prove(ctx, ch, code) or person is None or not person.active:
        raise challenges.failed()
    check_policy(ctx, password)
    set_password(person.id, password)
    end_sessions(person.id)
    store().personal_tokens.revoke_all(person.id, now())  # whoever had the account may have made tokens
    challenges.used(ch)
    ctx.changed("password", resource=person.id)
    ctx.emit(CredentialChanged(person=person.id, method="password", change="reset"))
    return {"status": "recovered"}
