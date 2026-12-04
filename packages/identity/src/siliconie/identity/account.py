"""A person's own account, offered in the ``member`` interface. Every operation acts on the signed-in person; none
takes another person's id."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from django.utils import timezone

from siliconie.kernel import Conflict, Context, Forbidden, Invalid, command, query

from . import challenges
from .authenticators import confirm_totp, new_recovery_codes, start_totp
from .crypto import keyed_hash, same
from .events import AccountClosed, CredentialChanged, IdentifierVerified
from .identifiers import deliverable, normalise
from .models import CLOSED, Credential, Identifier, Person, Session
from .passwords import check_policy, hash_password, matches
from .sessions import end_sessions, session_of
from .signin import _send_code
from . import totp

MEMBER = ["member"]


def me(ctx: Context) -> Person:
    if ctx.actor.kind != "person":
        raise Forbidden(code="person_required")
    person = Person.objects.filter(id=ctx.actor.id).first()
    if person is None:
        raise Forbidden(code="person_required")
    return person


def methods_of(person: Person) -> list[str]:
    return sorted(Credential.objects.filter(person=person, confirmed=True).values_list("method", flat=True))


@query("identity.me.show", permission="identity.me.read", audiences=MEMBER)
def show_me(ctx: Context) -> dict[str, Any]:
    person = me(ctx)
    return {
        "id": person.id, "display_name": person.display_name, "locale": person.locale,
        "time_zone": person.time_zone, "status": person.status,
        "identifiers": [{"id": i.id, "kind": i.kind, "value": i.value, "verified": i.verified_at is not None}
                        for i in person.identifiers.order_by("created_at")],
        "methods": methods_of(person),
    }


@dataclass
class UpdateMe:
    display_name: str | None = None
    locale: str | None = None
    time_zone: str | None = None


@command("identity.me.update", permission="identity.me.update", audiences=MEMBER)
def update_me(ctx: Context, data: UpdateMe) -> dict[str, Any]:
    import zoneinfo

    person = me(ctx)
    changed = []
    if data.display_name is not None:
        if len(data.display_name) > 200:
            raise Invalid(fields={"display_name": "too_long"})
        person.display_name = data.display_name.strip()
        changed.append("display_name")
    if data.locale is not None:
        if not 2 <= len(data.locale) <= 20:
            raise Invalid(fields={"locale": "invalid"})
        person.locale = data.locale
        changed.append("locale")
    if data.time_zone is not None:
        if data.time_zone not in zoneinfo.available_timezones():
            raise Invalid(fields={"time_zone": "invalid"})
        person.time_zone = data.time_zone
        changed.append("time_zone")
    if changed:
        person.save(update_fields=changed)
    ctx.changed(*changed, resource=person.id)
    return show_me(ctx)


# Identifiers --------------------------------------------------------------------------------------------------

@dataclass
class NewIdentifier:
    identifier: str


@command("identity.identifier.add", permission="identity.me.update", audiences=MEMBER)
def add_identifier(ctx: Context, data: NewIdentifier) -> dict[str, Any]:
    """Add an email address or phone number; it is usable once verified with the code sent to it."""
    person = me(ctx)
    kind, value = normalise(data.identifier)
    deliverable(kind)
    challenges.throttle(ctx, value)
    taken = Identifier.objects.filter(value=value).exists()
    ch = challenges.new(ctx, "verify", f"{'email' if kind == 'email' else 'sms'}_code", person=person,
                        data={"kind": kind, "value": value})
    return {"challenge": ch.id, **_send_code(ctx, ch, kind, value, not taken)}


@dataclass
class VerifyIdentifier:
    challenge: UUID
    code: str


@command("identity.identifier.verify", permission="identity.me.update", audiences=MEMBER)
def verify_identifier(ctx: Context, data: VerifyIdentifier) -> dict[str, Any]:
    person = me(ctx)
    ch = challenges.load(data.challenge, {"verify"})
    challenges.attempt(ctx, ch)
    if ch.person_id != person.id or not same(keyed_hash(f"code|{ch.id}", data.code.strip()), ch.code_hash):
        raise challenges.failed()
    if Identifier.objects.filter(value=ch.data["value"]).exists():
        raise challenges.failed()
    now = timezone.now()
    ident = Identifier.objects.create(person=person, kind=ch.data["kind"], value=ch.data["value"], verified_at=now,
                                      created_at=now)
    challenges.used(ch)
    ctx.changed("identifiers", resource=person.id)
    ctx.emit(IdentifierVerified(person=person.id, identifier=ident.id, kind=ident.kind))
    return {"id": ident.id, "kind": ident.kind, "value": ident.value, "verified": True}


@dataclass
class IdentifierId:
    id: UUID


@command("identity.identifier.remove", permission="identity.me.update", audiences=MEMBER)
def remove_identifier(ctx: Context, data: IdentifierId) -> dict[str, Any]:
    person = me(ctx)
    ident = Identifier.objects.filter(id=data.id, person=person).first()
    if ident is None:
        from siliconie.kernel import NotFound

        raise NotFound()
    others = person.identifiers.exclude(id=ident.id).filter(verified_at__isnull=False)
    if ident.verified_at is not None and not others.exists():
        raise Conflict(code="last_identifier")
    ident.delete()
    ctx.changed("identifiers", resource=person.id)
    return {"removed": data.id}


# Credentials --------------------------------------------------------------------------------------------------

@dataclass
class ChangePassword:
    new_password: str
    current_password: str = ""


@command("identity.password.change", permission="identity.me.factors", audiences=MEMBER)
def change_password(ctx: Context, data: ChangePassword) -> dict[str, Any]:
    """Set or change the password. Every other session ends."""
    person = me(ctx)
    cred = Credential.objects.filter(person=person, method="password").first()
    if cred is not None and not matches(data.current_password, cred.data.get("hash")):
        raise Invalid(fields={"current_password": "wrong"})
    check_policy(ctx, data.new_password, "new_password")
    Credential.objects.update_or_create(person=person, method="password",
                                        defaults={"data": {"hash": hash_password(data.new_password)},
                                                  "confirmed": True, "created_at": timezone.now()})
    end_sessions(person, keep=session_of(ctx.actor))
    ctx.changed("password", resource=person.id)
    ctx.emit(CredentialChanged(person=person.id, method="password", change="set"))
    return {"status": "changed"}


@dataclass
class Method:
    method: str


@command("identity.second_factor.enroll", permission="identity.me.factors", audiences=MEMBER)
def enroll(ctx: Context, data: Method) -> dict[str, Any]:
    """Start adding an authenticator app. The secret is shown here once; confirm it with a code."""
    person = me(ctx)
    if data.method != "totp" or "totp" not in (ctx.settings("identity.methods.second") or []):
        raise Invalid(fields={"method": "not_offered"})
    _cred, secret = start_totp(person)
    account = person.identifiers.order_by("created_at").values_list("value", flat=True).first() or str(person.id)
    return {"method": "totp", "secret": secret, "uri": totp.uri(secret, account)}


@dataclass
class Confirm:
    method: str
    code: str


@command("identity.second_factor.confirm", permission="identity.me.factors", audiences=MEMBER)
def confirm(ctx: Context, data: Confirm) -> dict[str, Any]:
    """Confirm an authenticator app with a code from it. Recovery codes are issued the first time, shown once."""
    person = me(ctx)
    cred = Credential.objects.filter(person=person, method=data.method, confirmed=False).first()
    if cred is None or data.method != "totp" or not confirm_totp(cred, data.code):
        raise Invalid(fields={"code": "wrong"})
    cred.confirmed = True
    cred.save(update_fields=["confirmed"])
    out: dict[str, Any] = {"method": data.method, "confirmed": True}
    if not Credential.objects.filter(person=person, method="recovery_code").exists():
        out["recovery_codes"] = new_recovery_codes(person)
    ctx.changed("second_factor", resource=person.id)
    ctx.emit(CredentialChanged(person=person.id, method=data.method, change="set"))
    return out


@command("identity.second_factor.remove", permission="identity.me.factors", audiences=MEMBER)
def remove_factor(ctx: Context, data: Method) -> dict[str, Any]:
    """Remove a second factor. Only a session that proved two factors may do it."""
    person = me(ctx)
    if ctx.actor.assurance < 2:
        raise Forbidden(code="second_factor_required")
    deleted, _counts = Credential.objects.filter(person=person, method=data.method).exclude(method="password").delete()
    if not deleted:
        raise Invalid(fields={"method": "not_enrolled"})
    if not Credential.objects.filter(person=person, method="totp").exists():
        Credential.objects.filter(person=person, method="recovery_code").delete()
    ctx.changed("second_factor", resource=person.id)
    ctx.emit(CredentialChanged(person=person.id, method=data.method, change="removed"))
    return {"removed": data.method}


@command("identity.recovery_codes.renew", permission="identity.me.factors", audiences=MEMBER)
def renew_recovery_codes(ctx: Context) -> dict[str, Any]:
    """Replace the recovery codes; the new ones are shown once."""
    person = me(ctx)
    if not Credential.objects.filter(person=person, method="totp", confirmed=True).exists():
        raise Conflict(code="no_second_factor")
    codes = new_recovery_codes(person)
    ctx.changed("recovery_codes", resource=person.id)
    ctx.emit(CredentialChanged(person=person.id, method="recovery_code", change="set"))
    return {"recovery_codes": codes}


# Sessions and closing -----------------------------------------------------------------------------------------

@query("identity.sessions.list", permission="identity.me.sessions", audiences=MEMBER)
def list_sessions(ctx: Context) -> list[dict[str, Any]]:
    person, current = me(ctx), session_of(ctx.actor)
    now = timezone.now()
    rows = Session.objects.filter(person=person, ended_at__isnull=True, expires_at__gt=now).order_by("-created_at")
    return [{"id": s.id, "audience": s.audience, "assurance": s.assurance, "methods": s.methods,
             "created_at": s.created_at, "last_seen_at": s.last_seen_at, "expires_at": s.expires_at,
             "current": s.id == current} for s in rows]


@dataclass
class SessionId:
    id: UUID


@command("identity.sessions.end", permission="identity.me.sessions", audiences=MEMBER)
def end_session(ctx: Context, data: SessionId) -> dict[str, Any]:
    person = me(ctx)
    if not Session.objects.filter(id=data.id, person=person, ended_at__isnull=True).update(ended_at=timezone.now()):
        from siliconie.kernel import NotFound

        raise NotFound()
    return {"ended": data.id}


def close(person: Person) -> None:
    """Close an account: identifiers, credentials and sessions go; a nameless tombstone stays."""
    person.identifiers.all().delete()
    person.credentials.all().delete()
    end_sessions(person)
    person.status, person.display_name, person.closed_at = CLOSED, "", timezone.now()
    person.save(update_fields=["status", "display_name", "closed_at"])


@command("identity.account.close", permission="identity.me.close", audiences=MEMBER)
def close_account(ctx: Context) -> dict[str, Any]:
    """Close your account for good."""
    person = me(ctx)
    close(person)
    ctx.changed("status", resource=person.id)
    ctx.emit(AccountClosed(person=person.id))
    return {"status": "closed"}


OPERATIONS = [show_me, update_me, add_identifier, verify_identifier, remove_identifier, change_password, enroll,
              confirm, remove_factor, renew_recovery_codes, list_sessions, end_session, close_account]
