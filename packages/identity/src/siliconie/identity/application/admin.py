"""Administration: service accounts and API keys for a container, and people across the platform."""
from __future__ import annotations

from datetime import timedelta
from typing import Any
from uuid import UUID

from siliconie.kernel import Address, Context, Forbidden, Invalid, NotFound, Page, page_of
from siliconie.kernel.delivery import send
from siliconie.kernel.ids import new_id

from ..domain import rules
from ..domain.entities import ACTIVE, CLOSED, EMAIL, LOCKED, PERSON, ApiKey, Person, ServiceAccount
from . import account as accounts, profiles
from .events import AccountClosed, ApiKeyIssued, ApiKeyRevoked, CredentialChanged, PersonLocked, PersonUnlocked
from .identifiers import parse
from .signin import register, release
from .ports import as_invalid, now, store
from .sessions import end_sessions, issue_key
from .tokens import revoke_all


# Service accounts and API keys --------------------------------------------------------------------------------

def account(ctx: Context, account_id: UUID) -> ServiceAccount:
    found = store().service_accounts.get(account_id, ctx.container.id)
    if found is None:
        raise NotFound()
    return found


def create_service_account(ctx: Context, name: str) -> ServiceAccount:
    with as_invalid():
        name = rules.check_name(name)
    created = ServiceAccount(id=new_id(), container_id=ctx.container.id, name=name, created_by=ctx.actor.id,
                             created_at=now())
    store().service_accounts.add(created)
    ctx.changed("name", resource=created.id)
    return created


def service_accounts(ctx: Context) -> list[ServiceAccount]:
    return store().service_accounts.of(ctx.container.id)


def disable_service_account(ctx: Context, account_id: UUID) -> ServiceAccount:
    found, at = account(ctx, account_id), now()
    found.disabled_at = found.disabled_at or at
    store().service_accounts.save(found)
    store().api_keys.revoke_all(found.id, at)
    ctx.changed("disabled", resource=found.id)
    return found


def issue_api_key(ctx: Context, account_id: UUID, label: str, days: int,
                  scopes: list[str] | None = None) -> tuple[ApiKey, str]:
    """A new key for a service account, and the key itself, which is shown once. Without scopes the key may do
    whatever the service account is granted."""
    found = account(ctx, account_id)
    with as_invalid():
        chosen = rules.check_scopes(scopes, required=False)
    if found.disabled_at is not None:
        raise Invalid(fields={"service_account": "disabled"})
    longest = int(ctx.settings("identity.api_key.max_lifetime")) // 86400
    if not 1 <= days <= longest:
        raise Invalid(fields={"days": "out_of_range"})
    key, prefix, key_hash = issue_key()
    at = now()
    row = ApiKey(id=new_id(), service_account_id=found.id, prefix=prefix, key_hash=key_hash, label=label[:200],
                 created_by=ctx.actor.id, created_at=at, expires_at=at + timedelta(days=days), scopes=list(chosen))
    store().api_keys.add(row)
    ctx.changed("api_key", resource=found.id)
    ctx.emit(ApiKeyIssued(service_account=found.id, key=row.id))
    return row, key


def api_keys(ctx: Context, account_id: UUID) -> list[ApiKey]:
    return store().api_keys.of(account(ctx, account_id).id)


def revoke_api_key(ctx: Context, key_id: UUID) -> ApiKey:
    key = store().api_keys.get(key_id, ctx.container.id)
    if key is None:
        raise NotFound()
    if key.revoked_at is None:
        key.revoked_at = now()
        store().api_keys.save(key)
        ctx.emit(ApiKeyRevoked(service_account=key.service_account_id, key=key.id))
    ctx.changed("revoked", resource=key.service_account_id)
    return key


# People across the platform -----------------------------------------------------------------------------------

def find_person(ctx: Context, identifier: str) -> UUID | None:
    _kind, value = parse(identifier)
    found = store().identifiers.find(value, verified=True)  # an unproved claim says nothing of who it is
    return found.person_id if found else None


def not_yourself(ctx: Context, person_id: UUID) -> None:
    """Staff do not act on their own account through staff tools: they use their own account's operations."""
    if ctx.actor.kind == "person" and ctx.actor.id == person_id:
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


def create_person(ctx: Context, email: str, display_name: str) -> tuple[Person, bool]:
    """A person with this email address, made if there is none, and told they can sign in with it."""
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
