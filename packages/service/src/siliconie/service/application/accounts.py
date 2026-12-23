"""Service accounts and their API keys, for a place's administrators."""
from __future__ import annotations

from datetime import timedelta
from uuid import UUID

from siliconie.kernel import Context, Invalid, NotFound, new_id

from ..domain import rules
from ..domain.entities import Account, Key
from .events import KeyIssued, KeyRevoked
from .ports import digest, now, refusals, store


def get(ctx: Context, account_id: UUID) -> Account:
    """One of this place's accounts."""
    found = store().accounts.get(account_id, ctx.container.id)
    if found is None:
        raise NotFound(code="service_account_not_found")
    return found


def create(ctx: Context, name: str) -> Account:
    with refusals():
        name = rules.check_name(name)
    made = Account(id=new_id(), container_id=ctx.container.id, name=name, created_by=ctx.actor.id, created_at=now())
    store().accounts.add(made)
    ctx.changed("name", resource=made.id)
    return made


def of_place(ctx: Context) -> list[Account]:
    return store().accounts.of(ctx.container.id)


def disable(ctx: Context, account_id: UUID) -> Account:
    """Disable an account and revoke its keys. Its actor is locked."""
    found, at = get(ctx, account_id), now()
    found.disabled_at = found.disabled_at or at
    store().accounts.save(found)
    store().keys.revoke_all(found.id, at)
    ctx.changed("disabled", resource=found.id)
    return found


def issue_key(ctx: Context, account_id: UUID, label: str, days: int,
              scopes: list[str] | None = None, test: bool = False) -> tuple[Key, str]:
    """A new key for an account, and the key itself, which is shown once. Without scopes the key may do whatever
    the account is granted."""
    found = get(ctx, account_id)
    longest = int(ctx.settings("service.key.max_lifetime")) // 86400
    with refusals():
        chosen = rules.check_scopes(scopes)
        rules.check_days(days, longest)
    if not found.active:
        raise Invalid(fields={"account": "disabled"})
    key, prefix = rules.new_key(test)
    at = now()
    row = Key(id=new_id(), account_id=found.id, prefix=prefix, key_hash=digest(key),
              label=(label or "")[:rules.MAX_LABEL],
              created_by=ctx.actor.id, created_at=at, expires_at=at + timedelta(days=days), scopes=list(chosen))
    store().keys.add(row)
    ctx.changed("key", resource=found.id)
    ctx.emit(KeyIssued(account=found.id, key=row.id))
    return row, key


def keys(ctx: Context, account_id: UUID) -> list[Key]:
    return store().keys.of(get(ctx, account_id).id)


def revoke_key(ctx: Context, key_id: UUID) -> Key:
    found = store().keys.get(key_id, ctx.container.id)
    if found is None:
        raise NotFound(code="service_key_not_found")
    if found.revoked_at is None:
        found.revoked_at = now()
        store().keys.save(found)
        ctx.emit(KeyRevoked(account=found.account_id, key=found.id))
    ctx.changed("revoked", resource=found.account_id)
    return found
