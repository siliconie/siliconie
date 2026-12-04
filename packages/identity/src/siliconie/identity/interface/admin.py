"""Operations for administrators: service accounts and API keys for a container (``manage``), and people across
the platform (``platform``)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, query

from ..application import admin, profiles
from ..domain.entities import ServiceAccount

MANAGE = ["manage"]
PLATFORM = ["platform"]


def _account(a: ServiceAccount) -> dict[str, Any]:
    return {"id": a.id, "name": a.name, "created_at": a.created_at, "disabled": a.disabled_at is not None}


@dataclass
class NewServiceAccount:
    name: str


@command("identity.service_account.create", permission="identity.service_account.manage", audiences=MANAGE)
def create_service_account(ctx: Context, data: NewServiceAccount) -> dict[str, Any]:
    """Create a service account for this container."""
    return _account(admin.create_service_account(ctx, data.name))


@query("identity.service_account.list", permission="identity.service_account.read", audiences=MANAGE)
def list_service_accounts(ctx: Context) -> list[dict[str, Any]]:
    """This container's service accounts."""
    return [_account(a) for a in admin.service_accounts(ctx)]


@dataclass
class AccountId:
    id: UUID


@command("identity.service_account.disable", permission="identity.service_account.manage", audiences=MANAGE)
def disable_service_account(ctx: Context, data: AccountId) -> dict[str, Any]:
    """Disable a service account; its keys are revoked."""
    return _account(admin.disable_service_account(ctx, data.id))


@dataclass
class NewKey:
    service_account: UUID
    label: str = ""
    days: int = 90
    scopes: list[str] | None = None


@command("identity.api_key.issue", permission="identity.api_key.manage", audiences=MANAGE)
def issue_api_key(ctx: Context, data: NewKey) -> dict[str, Any]:
    """Issue an API key. The key is shown here once and never again. With ``scopes`` it may do only those
    permissions (``area.*`` for an area); without, whatever the service account is granted."""
    row, key = admin.issue_api_key(ctx, data.service_account, data.label, data.days, data.scopes)
    return {"id": row.id, "key": key, "prefix": row.prefix, "scopes": row.scopes, "expires_at": row.expires_at}


@query("identity.api_key.list", permission="identity.service_account.read", audiences=MANAGE)
def list_api_keys(ctx: Context, data: AccountId) -> list[dict[str, Any]]:
    """A service account's keys. The keys themselves are never shown again."""
    return [{"id": k.id, "prefix": k.prefix, "label": k.label, "scopes": k.scopes, "created_at": k.created_at,
             "expires_at": k.expires_at, "revoked": k.revoked_at is not None, "last_used_at": k.last_used_at}
            for k in admin.api_keys(ctx, data.id)]


@dataclass
class KeyId:
    id: UUID


@command("identity.api_key.revoke", permission="identity.api_key.manage", audiences=MANAGE)
def revoke_api_key(ctx: Context, data: KeyId) -> dict[str, Any]:
    """Revoke an API key."""
    return {"revoked": admin.revoke_api_key(ctx, data.id).id}


@dataclass
class FindPerson:
    identifier: str


@query("identity.person.find", permission="identity.person.read", audiences=PLATFORM)
def find_person(ctx: Context, data: FindPerson) -> dict[str, Any]:
    """Find a person by an exact identifier."""
    return {"person": admin.find_person(ctx, data.identifier)}


@dataclass
class FindHandle:
    handle: str


@query("identity.handle.find", permission="identity.person.read", audiences=PLATFORM)
def find_handle(ctx: Context, data: FindHandle) -> dict[str, Any]:
    """Who holds a handle: a person or a represented actor."""
    held = profiles.owner_of(data.handle)
    return {"kind": held[0], "id": held[1]} if held else {"kind": None, "id": None}


@dataclass
class PersonId:
    id: UUID


@query("identity.person.show", permission="identity.person.read", resource="identity.person", audiences=PLATFORM)
def show_person(ctx: Context, data: PersonId) -> dict[str, Any]:
    """A person's profile, identifiers, methods and how many sessions they have open."""
    return admin.describe(admin.person(data.id))


@dataclass
class PeopleQuery(Page):
    status: str | None = None
    text: str | None = None


@query("identity.person.list", permission="identity.person.read", audiences=PLATFORM)
def list_people(ctx: Context, data: PeopleQuery) -> dict[str, Any]:
    """People across the platform, oldest first, a page at a time. ``text`` matches a name anywhere, or the
    start of an email address, phone number or handle."""
    return admin.people(ctx, data, status=data.status, text=data.text)


@dataclass
class NewPerson:
    email: str
    display_name: str = ""


@command("identity.person.create", permission="identity.person.manage", audiences=PLATFORM)
def create_person(ctx: Context, data: NewPerson) -> dict[str, Any]:
    """Make an account for someone by email address. They are told, and sign in with a code sent there."""
    found, created = admin.create_person(ctx, data.email, data.display_name)
    return {"id": found.id, "created": created}


@dataclass
class UpdatePerson:
    id: UUID
    display_name: str | None = None
    handle: str | None = None
    locale: str | None = None


@command("identity.person.update", permission="identity.person.manage", resource="identity.person",
         audiences=PLATFORM)
def update_person(ctx: Context, data: UpdatePerson) -> dict[str, Any]:
    """Correct a person's name, handle or language. Not for your own account."""
    found = admin.update_person(ctx, data.id, display_name=data.display_name, handle=data.handle,
                                locale=data.locale)
    return admin.describe(found)


@command("identity.person.close", permission="identity.person.manage", resource="identity.person",
         audiences=PLATFORM)
def close_person(ctx: Context, data: PersonId) -> dict[str, Any]:
    """Close a person's account for good, leaving a nameless record. Not for your own account."""
    found = admin.close_person(ctx, data.id)
    return {"id": found.id, "status": found.status}


@query("identity.person.sessions.list", permission="identity.person.sessions", resource="identity.person",
       audiences=PLATFORM)
def person_sessions(ctx: Context, data: PersonId) -> list[dict[str, Any]]:
    """A person's open sessions: when, from which device and address."""
    return admin.person_sessions(ctx, data.id)


@command("identity.person.lock", permission="identity.person.lock", resource="identity.person", audiences=PLATFORM)
def lock_person(ctx: Context, data: PersonId) -> dict[str, Any]:
    """Lock a person out: they cannot sign in, and their sessions end now."""
    found = admin.lock(ctx, data.id)
    return {"id": found.id, "status": found.status}


@command("identity.person.unlock", permission="identity.person.lock", resource="identity.person", audiences=PLATFORM)
def unlock_person(ctx: Context, data: PersonId) -> dict[str, Any]:
    """Let a locked person sign in again."""
    found = admin.unlock(ctx, data.id)
    return {"id": found.id, "status": found.status}


@command("identity.person.sessions.end", permission="identity.person.sessions", resource="identity.person",
         audiences=PLATFORM)
def end_person_sessions(ctx: Context, data: PersonId) -> dict[str, Any]:
    """End every session a person has open."""
    return {"ended": admin.end_person_sessions(ctx, data.id)}


@command("identity.person.factors.reset", permission="identity.person.factors", resource="identity.person",
         audiences=PLATFORM)
def reset_factors(ctx: Context, data: PersonId) -> dict[str, Any]:
    """Remove a person's second factors, for someone who lost their device. Their sessions end."""
    admin.reset_factors(ctx, data.id)
    return {"id": data.id, "reset": True}


OPERATIONS = [create_service_account, list_service_accounts, disable_service_account, issue_api_key, list_api_keys,
              revoke_api_key, find_person, find_handle, show_person, list_people, create_person, update_person,
              close_person, person_sessions, lock_person, unlock_person, end_person_sessions, reset_factors]
