"""Administration: people across the platform, for its staff."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Address, Context, Forbidden, Invalid, NotFound, Page, page_of
from siliconie.kernel.ids import new_id
from siliconie.kernel.delivery import send

from ..domain import rules
from ..domain.entities import ACTIVE, CLOSED, EMAIL, LOCKED, PERSON, Credential, Person
from . import account as accounts, profiles
from .events import AccountClosed, CredentialChanged, PersonLocked, PersonUnlocked
from .identifiers import parse
from .signin import register, release
from .ports import as_invalid, now, store
from .sessions import end_sessions
from .tokens import revoke_all


# People across the platform -----------------------------------------------------------------------------------

def find_person(ctx: Context, identifier: str) -> UUID | None:
    _kind, value = parse(identifier)
    found = store().identifiers.find(value, verified=True)  # an unproved claim says nothing of who it is
    return found.person_id if found else None


def not_yourself(ctx: Context, person_id: UUID) -> None:
    """Staff do not act on their own account through staff tools: they use their own account's operations."""
    if ctx.actor.is_a("person") and ctx.actor.id == person_id:
        raise Forbidden(code="not_on_yourself")


def people(ctx: Context, page: Page, *, status: str | None, text: str | None) -> dict[str, Any]:
    if status is not None and status not in (ACTIVE, LOCKED, CLOSED):
        raise Invalid(fields={"status": "invalid"})
    if text is not None and not 1 <= len(text.strip()) <= 100:
        raise Invalid(fields={"text": "invalid"})
    handles: dict[UUID, str] = {}

    def fetch(after: str | None, limit: int) -> list[Person]:
        found = store().people.page(after, limit, status=status, text=text)
        handles.update(store().handles.of_many(PERSON, [p.id for p in found]))
        return found

    return page_of(ctx, fetch, page, lambda p: {"id": p.id, "display_name": p.display_name, "status": p.status,
                                                "handle": handles.get(p.id), "created_at": p.created_at})


def create_person(ctx: Context, email: str, display_name: str, *, tell: bool = True) -> tuple[Person, bool]:
    """A person with this email address, made if there is none, and told they can sign in with it (unless
    ``tell`` is off, for people brought from another system who are told when it is time)."""
    kind, value = parse(email)
    if kind != EMAIL:
        raise Invalid(fields={"email": "identifier_expected"})
    with as_invalid():
        display_name = rules.check_display_name(display_name)
    found = store().identifiers.find(value, verified=True)
    if found is not None:
        return person(found.person_id), False
    release(value)
    created, _ident = register(ctx, kind, value, display_name)
    ctx.changed("person", resource=created.id)
    if tell:
        send(ctx, Address("email", value), "identity.welcome", {"name": display_name})
    return created, True


def update_person(ctx: Context, person_id: UUID, *, display_name: str | None, handle: str | None,
                  locale: str | None) -> Person:
    not_yourself(ctx, person_id)
    found, fields = person(person_id), []
    with as_invalid():
        if display_name is not None:
            found.display_name = rules.check_display_name(display_name)
            fields.append("display_name")
        if locale is not None:
            found.locale = rules.check_locale(locale)
            fields.append("locale")
    store().people.save(found)
    if handle is not None:
        profiles.set_handle(PERSON, found.id, handle)
        fields.append("handle")
    profiles.changed(ctx, PERSON, found.id, fields)
    return found


def close_person(ctx: Context, person_id: UUID) -> Person:
    not_yourself(ctx, person_id)
    found = person(person_id)
    if found.status != CLOSED:
        accounts.close(found)
        ctx.emit(AccountClosed(person=found.id))
    ctx.changed("status", resource=found.id)
    return found


def person_sessions(ctx: Context, person_id: UUID) -> list[dict[str, Any]]:
    return [accounts.shown_session(s) for s in store().sessions.current(person(person_id).id, now())]


def person(person_id: UUID) -> Person:
    found = store().people.get(person_id)
    if found is None:
        raise NotFound()
    return found


def describe(found: Person) -> dict[str, Any]:
    s = store()
    return {
        "id": found.id, "status": found.status, "display_name": found.display_name, "created_at": found.created_at,
        "handle": s.handles.of(PERSON, found.id), "avatar": found.avatar_file_id,
        "identifiers": [{"kind": i.kind, "value": i.value, "verified": i.verified}
                        for i in s.identifiers.of(found.id)],
        "methods": s.credentials.methods(found.id),
        "providers": sorted({k.provider for k in s.links.of(found.id)}),
        "active_sessions": len(s.sessions.current(found.id, now())),
    }


def lock(ctx: Context, person_id: UUID) -> Person:
    not_yourself(ctx, person_id)
    found = person(person_id)
    if found.status == ACTIVE:
        found.status = LOCKED
        store().people.save(found)
        ctx.emit(PersonLocked(person=found.id))
    end_sessions(found.id)
    ctx.changed("status")
    return found


def unlock(ctx: Context, person_id: UUID) -> Person:
    not_yourself(ctx, person_id)
    found = person(person_id)
    if found.status == LOCKED:
        found.status = ACTIVE
        store().people.save(found)
        ctx.emit(PersonUnlocked(person=found.id))
    ctx.changed("status")
    return found


def end_person_sessions(ctx: Context, person_id: UUID) -> int:
    not_yourself(ctx, person_id)
    return end_sessions(person(person_id).id)


def reset_factors(ctx: Context, person_id: UUID) -> None:
    not_yourself(ctx, person_id)
    found = person(person_id)
    store().credentials.remove(found.id, ["totp", "recovery_code"])
    end_sessions(found.id)
    revoke_all(found.id)
    ctx.changed("second_factor")
    ctx.emit(CredentialChanged(person=found.id, method="second_factor", change="reset"))


def reset_password(ctx: Context, person_id: UUID) -> None:
    """Take away a person's password, for someone who forgot it: every session ends and they are told by email.
    They sign in with a code sent to their address, then set a new password (no current one is asked)."""
    from .notices import _when, notify

    not_yourself(ctx, person_id)
    found = person(person_id)
    store().credentials.remove(found.id, ["password"])
    end_sessions(found.id)
    revoke_all(found.id)
    ctx.changed("password", resource=found.id)
    ctx.emit(CredentialChanged(person=found.id, method="password", change="reset"))
    notify(ctx, found.id, "identity.notice.password_reset", {"when": _when(now())})


def reset_pins(ctx: Context, person_id: UUID) -> None:
    """Ask a person's apps to forget the PINs they keep on the device (an app or lock PIN), for someone who forgot
    theirs: each app asks for a new one. Their sessions end, so the apps see it at the next sign-in."""
    from dataclasses import replace

    not_yourself(ctx, person_id)
    found = person(person_id)
    store().people.save(replace(found, pins_reset_at=now()))
    end_sessions(found.id)
    ctx.changed("pins", resource=found.id)
    # other packages keeping PINs of their own (a payout PIN, say) clear them too
    ctx.emit(CredentialChanged(person=found.id, method="pins", change="reset"))


def bring_password(person_id: UUID, encoded: str) -> bool:
    """Keep a password hash brought from another system, so the person signs in with the password they had there.
    Only for someone with no password here yet: one set here is never replaced. The hash is checked through
    Django's hashers (so the scheme must be among ``PASSWORD_HASHERS``) and is rehashed with the current scheme the
    first time it matches. Whether it was kept."""
    encoded = (encoded or "").strip()
    if not encoded or "$" not in encoded:
        return False
    s = store()
    if s.people.get(person_id) is None or s.credentials.get(person_id, "password", confirmed=None) is not None:
        return False
    s.credentials.put(Credential(id=new_id(), person_id=person_id, method="password", created_at=now(),
                                 data={"hash": encoded}))
    return True
