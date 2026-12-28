"""A person's own account. Every use case acts on the signed-in person; none takes another person's id."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, Forbidden, Invalid, NotFound
from siliconie.kernel.ids import new_id

from ..domain import rules, totp
from ..domain.entities import CLOSED, PERSON, Identifier, Person
from ..domain.identifiers import code_method
from . import challenges, profiles
from .authenticators import confirm_totp, new_recovery_codes, start_totp
from .events import AccountClosed, CredentialChanged, IdentifierVerified
from .identifiers import deliverable, parse
from .passwords import check_policy, matches
from .ports import as_invalid, now, store
from .sessions import end_sessions, session_of
from . import signin
from .signin import set_password


def me(ctx: Context) -> Person:
    person = store().people.get(ctx.actor.id) if ctx.actor.is_a("person") else None
    if person is None:
        raise Forbidden(code="person_required")
    return person


def profile(person: Person) -> dict[str, Any]:
    s = store()
    return {
        "id": person.id, "display_name": person.display_name, "locale": person.locale,
        "time_zone": person.time_zone, "status": person.status,
        "handle": s.handles.of(PERSON, person.id), "avatar": person.avatar_file_id,
        "identifiers": [{"id": i.id, "kind": i.kind, "value": i.value, "verified": i.verified}
                        for i in s.identifiers.of(person.id)],
        "methods": s.credentials.methods(person.id),
    }


def update(ctx: Context, *, display_name: str | None = None, locale: str | None = None,
           time_zone: str | None = None, handle: str | None = None) -> Person:
    """Change what is given; ``handle=""`` takes the handle away."""
    person = me(ctx)
    changed = []
    with as_invalid():
        if display_name is not None:
            person.display_name = rules.check_display_name(display_name)
            changed.append("display_name")
        if locale is not None:
            person.locale = rules.check_locale(locale)
            changed.append("locale")
        if time_zone is not None:
            person.time_zone = rules.check_time_zone(time_zone)
            changed.append("time_zone")
    if changed:
        store().people.save(person)
    if handle is not None:
        profiles.set_handle(PERSON, person.id, handle)
        changed.append("handle")
    profiles.changed(ctx, PERSON, person.id, changed)
    return person


def set_avatar(ctx: Context, file_id: UUID | None) -> Person:
    person = me(ctx)
    profiles.person_avatar(ctx, person, file_id)
    return person


# Identifiers --------------------------------------------------------------------------------------------------

def add_identifier(ctx: Context, identifier: str) -> dict[str, Any]:
    person = me(ctx)
    kind, value = parse(identifier)
    deliverable(kind)
    challenges.throttle(ctx, value)
    found = store().identifiers.find(value)
    taken = found is not None and found.verified  # an unproved claim, even another's, can still be proved
    ch = challenges.new(ctx, "verify", code_method(kind), person=person.id, data={"kind": kind, "value": value})
    return {"challenge": ch.id, **challenges.send_code(ctx, ch, kind, value, not taken)}


def verify_identifier(ctx: Context, challenge: UUID, code: str) -> Identifier:
    person = me(ctx)
    ch = challenges.load(challenge, {"verify"})
    challenges.attempt(ctx, ch)
    if ch.person_id != person.id or not challenges.code_matches(ch, code):
        raise challenges.failed()
    s, at = store(), now()
    found = s.identifiers.find(ch.data["value"])
    if found is not None and found.verified:
        raise challenges.failed()
    if found is not None and found.person_id == person.id:  # proving one given at sign-up
        ident = found
        ident.verified_at = at
        s.identifiers.save(ident)
    else:
        signin.release(ch.data["value"])  # someone else claimed it without proving it
        ident = Identifier(id=new_id(), person_id=person.id, kind=ch.data["kind"], value=ch.data["value"],
                           verified_at=at, created_at=at)
        s.identifiers.add(ident)
    challenges.used(ch)
    ctx.changed("identifiers", resource=person.id)
    ctx.emit(IdentifierVerified(person=person.id, identifier=ident.id, kind=ident.kind))
    return ident


def remove_identifier(ctx: Context, identifier_id: UUID) -> None:
    person, s = me(ctx), store()
    ident = s.identifiers.get(identifier_id, person.id)
    if ident is None:
        raise NotFound()
    others = [i for i in s.identifiers.of(person.id, verified=True) if i.id != ident.id]
    if ident.verified and not others:
        raise Conflict(code="last_identifier")
    s.identifiers.remove(ident.id)
    ctx.changed("identifiers", resource=person.id)


# Credentials --------------------------------------------------------------------------------------------------

def _guard(ctx: Context, person: Person) -> None:
    """A session with one factor may set up a person's first authenticator, never change factors they already
    have: those need the session raised to two factors first."""
    if ctx.actor.assurance < 2 and store().credentials.get(person.id, "totp") is not None:
        raise Forbidden(code="second_factor_required")


def change_password(ctx: Context, new_password: str, current_password: str) -> None:
    person = me(ctx)
    _guard(ctx, person)
    cred = store().credentials.get(person.id, "password", confirmed=None)
    if cred is not None and not matches(current_password, cred.data.get("hash")):
        raise Invalid(fields={"current_password": "wrong"})
    check_policy(ctx, new_password, "new_password")
    set_password(person.id, new_password)
    end_sessions(person.id, keep=session_of(ctx.actor))
    ctx.changed("password", resource=person.id)
    ctx.emit(CredentialChanged(person=person.id, method="password", change="set"))


def enroll(ctx: Context, method: str) -> dict[str, Any]:
    person = me(ctx)
    _guard(ctx, person)
    if method != "totp" or "totp" not in (ctx.settings("identity.methods.second") or []):
        raise Invalid(fields={"method": "not_offered"})
    secret = start_totp(person.id)
    idents = store().identifiers.of(person.id)
    account = idents[0].value if idents else str(person.id)
    issuer = str(ctx.settings("identity.totp.issuer") or "").strip() or "Siliconie"
    return {"method": "totp", "secret": secret, "uri": totp.uri(secret, account, issuer)}


def confirm(ctx: Context, method: str, code: str) -> dict[str, Any]:
    person, s = me(ctx), store()
    _guard(ctx, person)
    cred = s.credentials.get(person.id, method, confirmed=False)
    if cred is None or method != "totp" or not confirm_totp(cred, code):
        raise Invalid(fields={"code": "wrong"})
    cred.confirmed = True
    s.credentials.save(cred)
    out: dict[str, Any] = {"method": method, "confirmed": True}
    if s.credentials.get(person.id, "recovery_code", confirmed=None) is None:
        out["recovery_codes"] = new_recovery_codes(person.id)
    ctx.changed("second_factor", resource=person.id)
    ctx.emit(CredentialChanged(person=person.id, method=method, change="set"))
    return out


def remove_factor(ctx: Context, method: str) -> None:
    person, s = me(ctx), store()
    if ctx.actor.assurance < 2:
        raise Forbidden(code="second_factor_required")
    if method == "password" or not s.credentials.remove(person.id, [method]):
        raise Invalid(fields={"method": "not_enrolled"})
    if s.credentials.get(person.id, "totp", confirmed=None) is None:
        s.credentials.remove(person.id, ["recovery_code"])
    ctx.changed("second_factor", resource=person.id)
    ctx.emit(CredentialChanged(person=person.id, method=method, change="removed"))


def renew_recovery_codes(ctx: Context) -> list[str]:
    person = me(ctx)
    _guard(ctx, person)
    if store().credentials.get(person.id, "totp") is None:
        raise Conflict(code="no_second_factor")
    codes = new_recovery_codes(person.id)
    ctx.changed("recovery_codes", resource=person.id)
    ctx.emit(CredentialChanged(person=person.id, method="recovery_code", change="set"))
    return codes


# Sessions and closing -----------------------------------------------------------------------------------------

def sessions(ctx: Context) -> list[dict[str, Any]]:
    person, current = me(ctx), session_of(ctx.actor)
    return [{**shown_session(s), "current": s.id == current} for s in store().sessions.current(person.id, now())]


def shown_session(s: Any) -> dict[str, Any]:
    return {"id": s.id, "audience": s.audience, "assurance": s.assurance, "methods": s.methods,
            "device": s.device, "address": s.address, "created_at": s.created_at, "last_seen_at": s.last_seen_at,
            "expires_at": s.expires_at}


def end_session(ctx: Context, session_id: UUID) -> None:
    person = me(ctx)
    if not store().sessions.end(person.id, now(), only=session_id):
        raise NotFound()


def close(person: Person) -> None:
    """Close an account: identifiers, credentials, sessions, handle and avatar go; a nameless tombstone stays."""
    s = store()
    s.handles.release(PERSON, person.id)
    s.identifiers.remove_all(person.id)
    s.credentials.remove_all(person.id)
    s.links.remove_all(person.id)
    s.personal_tokens.remove_all(person.id)
    end_sessions(person.id)
    person.status, person.display_name, person.avatar_file_id, person.closed_at = CLOSED, "", None, now()
    s.people.save(person)


def close_account(ctx: Context) -> None:
    person = me(ctx)
    close(person)
    ctx.changed("status", resource=person.id)
    ctx.emit(AccountClosed(person=person.id))
