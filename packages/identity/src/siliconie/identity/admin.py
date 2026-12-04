"""Operations for administrators: service accounts and API keys for a container (``manage``), and people across
the platform (``platform``)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import Any
from uuid import UUID

from django.utils import timezone

from siliconie.kernel import Context, Invalid, NotFound, command, query

from .events import ApiKeyIssued, ApiKeyRevoked, CredentialChanged, PersonLocked, PersonUnlocked
from .identifiers import normalise
from .models import ACTIVE, LOCKED, ApiKey, Credential, Identifier, Person, ServiceAccount
from .sessions import end_sessions, issue_key

MANAGE = ["manage"]
PLATFORM = ["platform"]


# Service accounts and API keys --------------------------------------------------------------------------------

@dataclass
class NewServiceAccount:
    name: str


def _account(ctx: Context, account_id: UUID) -> ServiceAccount:
    found = ServiceAccount.objects.filter(id=account_id, container_id=ctx.container.id).first()
    if found is None:
        raise NotFound()
    return found


def _show_account(a: ServiceAccount) -> dict[str, Any]:
    return {"id": a.id, "name": a.name, "created_at": a.created_at, "disabled": a.disabled_at is not None}


@command("identity.service_account.create", permission="identity.service_account.manage", audiences=MANAGE)
def create_service_account(ctx: Context, data: NewServiceAccount) -> dict[str, Any]:
    name = data.name.strip()
    if not 1 <= len(name) <= 200:
        raise Invalid(fields={"name": "required"})
    account = ServiceAccount.objects.create(container_id=ctx.container.id, name=name, created_by=ctx.actor.id,
                                            created_at=timezone.now())
    ctx.changed("name", resource=account.id)
    return _show_account(account)


@query("identity.service_account.list", permission="identity.service_account.read", audiences=MANAGE)
def list_service_accounts(ctx: Context) -> list[dict[str, Any]]:
    return [_show_account(a) for a in ServiceAccount.objects.filter(container_id=ctx.container.id).order_by("id")]


@dataclass
class AccountId:
    id: UUID


@command("identity.service_account.disable", permission="identity.service_account.manage", audiences=MANAGE)
def disable_service_account(ctx: Context, data: AccountId) -> dict[str, Any]:
    account = _account(ctx, data.id)
    now = timezone.now()
    account.disabled_at = account.disabled_at or now
    account.save(update_fields=["disabled_at"])
    account.keys.filter(revoked_at__isnull=True).update(revoked_at=now)
    ctx.changed("disabled", resource=account.id)
    return _show_account(account)


@dataclass
class NewKey:
    service_account: UUID
    label: str = ""
    days: int = 90


@command("identity.api_key.issue", permission="identity.api_key.manage", audiences=MANAGE)
def issue_api_key(ctx: Context, data: NewKey) -> dict[str, Any]:
    """Issue an API key. The key is shown here once and never again."""
    account = _account(ctx, data.service_account)
    if account.disabled_at is not None:
        raise Invalid(fields={"service_account": "disabled"})
    longest = int(ctx.settings("identity.api_key.max_lifetime")) // 86400
    if not 1 <= data.days <= longest:
        raise Invalid(fields={"days": "out_of_range"})
    key, prefix, key_hash = issue_key()
    now = timezone.now()
    row = ApiKey.objects.create(service_account=account, prefix=prefix, key_hash=key_hash, label=data.label[:200],
                                created_by=ctx.actor.id, created_at=now, expires_at=now + timedelta(days=data.days))
    ctx.changed("api_key", resource=account.id)
    ctx.emit(ApiKeyIssued(service_account=account.id, key=row.id))
    return {"id": row.id, "key": key, "prefix": prefix, "expires_at": row.expires_at}


@query("identity.api_key.list", permission="identity.service_account.read", audiences=MANAGE)
def list_api_keys(ctx: Context, data: AccountId) -> list[dict[str, Any]]:
    account = _account(ctx, data.id)
    return [{"id": k.id, "prefix": k.prefix, "label": k.label, "created_at": k.created_at,
             "expires_at": k.expires_at, "revoked": k.revoked_at is not None, "last_used_at": k.last_used_at}
            for k in account.keys.order_by("id")]


@dataclass
class KeyId:
    id: UUID


@command("identity.api_key.revoke", permission="identity.api_key.manage", audiences=MANAGE)
def revoke_api_key(ctx: Context, data: KeyId) -> dict[str, Any]:
    key = ApiKey.objects.filter(id=data.id, service_account__container_id=ctx.container.id).first()
    if key is None:
        raise NotFound()
    if key.revoked_at is None:
        key.revoked_at = timezone.now()
        key.save(update_fields=["revoked_at"])
        ctx.emit(ApiKeyRevoked(service_account=key.service_account_id, key=key.id))
    ctx.changed("revoked", resource=key.service_account_id)
    return {"revoked": key.id}


# People across the platform -----------------------------------------------------------------------------------

@dataclass
class FindPerson:
    identifier: str


@query("identity.person.find", permission="identity.person.read", audiences=PLATFORM)
def find_person(ctx: Context, data: FindPerson) -> dict[str, Any]:
    """Find a person by an exact identifier."""
    _kind, value = normalise(data.identifier)
    person_id = Identifier.objects.filter(value=value).values_list("person_id", flat=True).first()
    return {"person": person_id}


@dataclass
class PersonId:
    id: UUID


def _person(data: PersonId) -> Person:
    person = Person.objects.filter(id=data.id).first()
    if person is None:
        raise NotFound()
    return person


@query("identity.person.show", permission="identity.person.read", resource="identity.person", audiences=PLATFORM)
def show_person(ctx: Context, data: PersonId) -> dict[str, Any]:
    person = _person(data)
    return {
        "id": person.id, "status": person.status, "display_name": person.display_name,
        "created_at": person.created_at,
        "identifiers": [{"kind": i.kind, "value": i.value, "verified": i.verified_at is not None}
                        for i in person.identifiers.order_by("created_at")],
        "methods": sorted(Credential.objects.filter(person=person, confirmed=True).values_list("method", flat=True)),
        "active_sessions": person.sessions.filter(ended_at__isnull=True, expires_at__gt=timezone.now()).count(),
    }


@command("identity.person.lock", permission="identity.person.lock", resource="identity.person", audiences=PLATFORM)
def lock_person(ctx: Context, data: PersonId) -> dict[str, Any]:
    """Lock a person out: they cannot sign in, and their sessions end now."""
    person = _person(data)
    if person.status == ACTIVE:
        person.status = LOCKED
        person.save(update_fields=["status"])
        ctx.emit(PersonLocked(person=person.id))
    end_sessions(person)
    ctx.changed("status")
    return {"id": person.id, "status": person.status}


@command("identity.person.unlock", permission="identity.person.lock", resource="identity.person", audiences=PLATFORM)
def unlock_person(ctx: Context, data: PersonId) -> dict[str, Any]:
    person = _person(data)
    if person.status == LOCKED:
        person.status = ACTIVE
        person.save(update_fields=["status"])
        ctx.emit(PersonUnlocked(person=person.id))
    ctx.changed("status")
    return {"id": person.id, "status": person.status}


@command("identity.person.sessions.end", permission="identity.person.sessions", resource="identity.person",
         audiences=PLATFORM)
def end_person_sessions(ctx: Context, data: PersonId) -> dict[str, Any]:
    person = _person(data)
    return {"ended": end_sessions(person)}


@command("identity.person.factors.reset", permission="identity.person.factors", resource="identity.person",
         audiences=PLATFORM)
def reset_factors(ctx: Context, data: PersonId) -> dict[str, Any]:
    """Remove a person's second factors, for someone who lost their device. Their sessions end."""
    person = _person(data)
    Credential.objects.filter(person=person, method__in=["totp", "recovery_code"]).delete()
    end_sessions(person)
    ctx.changed("second_factor")
    ctx.emit(CredentialChanged(person=person.id, method="second_factor", change="reset"))
    return {"id": person.id, "reset": True}


OPERATIONS = [create_service_account, list_service_accounts, disable_service_account, issue_api_key, list_api_keys,
              revoke_api_key, find_person, show_person, lock_person, unlock_person, end_person_sessions,
              reset_factors]
