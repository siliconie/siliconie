"""Operations for a place's administrators (``manage``): its service accounts and their API keys."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import accounts
from ..domain import rules
from ..domain.entities import Account, Key

MANAGE = ["manage"]
ACCOUNTS, READ, KEYS = "service.account.manage", "service.account.read", "service.key.manage"
PERMISSIONS = [ACCOUNTS, READ, KEYS]


def _account(a: Account) -> dict[str, Any]:
    return {"id": a.id, "name": a.name, "created_at": a.created_at, "disabled": not a.active}


def _key(k: Key) -> dict[str, Any]:
    return {"id": k.id, "prefix": k.prefix, "label": k.label, "scopes": k.scopes, "created_at": k.created_at,
            "expires_at": k.expires_at, "revoked": k.revoked_at is not None, "last_used_at": k.last_used_at,
            "test": rules.is_test(k.prefix)}


@dataclass
class NewAccount:
    name: str


@command("service.account.create", permission=ACCOUNTS, audiences=MANAGE)
def create_account(ctx: Context, data: NewAccount) -> dict[str, Any]:
    """Create a service account for this place."""
    return _account(accounts.create(ctx, data.name))


@query("service.account.list", permission=READ, audiences=MANAGE)
def list_accounts(ctx: Context) -> list[dict[str, Any]]:
    """This place's service accounts."""
    return [_account(a) for a in accounts.of_place(ctx)]


@dataclass
class AccountId:
    id: UUID


@command("service.account.disable", permission=ACCOUNTS, audiences=MANAGE)
def disable_account(ctx: Context, data: AccountId) -> dict[str, Any]:
    """Disable a service account; its keys are revoked."""
    return _account(accounts.disable(ctx, data.id))


@dataclass
class NewKey:
    account: UUID
    label: str = ""
    days: int = 90
    scopes: list[str] | None = None
    test: bool = False  # a test key: it starts sk_test_


@command("service.key.issue", permission=KEYS, audiences=MANAGE)
def issue_key(ctx: Context, data: NewKey) -> dict[str, Any]:
    """Issue an API key. The key is shown here once and never again. With ``scopes`` it may do only those
    permissions (``area.*`` for an area); without, whatever the service account is granted."""
    row, key = accounts.issue_key(ctx, data.account, data.label, data.days, data.scopes, data.test)
    return {**_key(row), "key": key}


@query("service.key.list", permission=READ, audiences=MANAGE)
def list_keys(ctx: Context, data: AccountId) -> list[dict[str, Any]]:
    """A service account's keys. The keys themselves are never shown again."""
    return [_key(k) for k in accounts.keys(ctx, data.id)]


@dataclass
class KeyId:
    id: UUID


@command("service.key.revoke", permission=KEYS, audiences=MANAGE)
def revoke_key(ctx: Context, data: KeyId) -> dict[str, Any]:
    """Revoke an API key at once."""
    return _key(accounts.revoke_key(ctx, data.id))


OPERATIONS = [create_account, list_accounts, disable_account, issue_key, list_keys, revoke_key]
