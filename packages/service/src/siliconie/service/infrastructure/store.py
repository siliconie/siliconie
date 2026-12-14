"""Service's store on Django's ORM. Each account is also an actor of kind ``service``, kept through actor's
interface."""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from siliconie.kernel import plugin

from siliconie.actor.interface import api as actors

from ..application.ports import Store
from ..domain import entities as e
from . import models as m

_ACCOUNT = ("id", "container_id", "name", "created_by", "created_at", "disabled_at")
_KEY = ("id", "prefix", "key_hash", "label", "created_by", "created_at", "expires_at", "revoked_at", "last_used_at",
        "scopes")


def _account(row: m.Account) -> e.Account:
    return e.Account(**{f: getattr(row, f) for f in _ACCOUNT})


def _key(row: m.Key) -> e.Key:
    return e.Key(account_id=row.account_id, **{f: getattr(row, f) for f in _KEY})


class Accounts:
    def get(self, account_id: UUID, container_id: UUID | None = None) -> e.Account | None:
        rows = m.Account.objects.filter(id=account_id)
        if container_id:
            rows = rows.filter(container_id=container_id)
        row = rows.first()
        return _account(row) if row else None

    def of(self, container_id: UUID) -> list[e.Account]:
        return [_account(r) for r in m.Account.objects.filter(container_id=container_id).order_by("id")]

    def add(self, account: e.Account) -> None:
        actors.create(e.SERVICE, account.name, actor_id=account.id, created_at=account.created_at)
        m.Account.objects.create(**{f: getattr(account, f) for f in _ACCOUNT})

    def save(self, account: e.Account) -> None:
        m.Account.objects.filter(id=account.id).update(**{f: getattr(account, f) for f in _ACCOUNT if f != "id"})
        actors.sync(account.id, display_name=account.name, status="active" if account.active else "locked")


class Keys:
    def by_hash(self, key_hash: str) -> e.Key | None:
        row = m.Key.objects.filter(key_hash=key_hash, revoked_at__isnull=True).first()
        return _key(row) if row else None

    def get(self, key_id: UUID, container_id: UUID | None = None) -> e.Key | None:
        rows = m.Key.objects.filter(id=key_id)
        if container_id:
            rows = rows.filter(account__container_id=container_id)
        row = rows.first()
        return _key(row) if row else None

    def of(self, account_id: UUID) -> list[e.Key]:
        return [_key(r) for r in m.Key.objects.filter(account_id=account_id).order_by("id")]

    def add(self, key: e.Key) -> None:
        m.Key.objects.create(account_id=key.account_id, **{f: getattr(key, f) for f in _KEY})

    def save(self, key: e.Key) -> None:
        m.Key.objects.filter(id=key.id).update(**{f: getattr(key, f) for f in _KEY if f != "id"})

    def touch(self, key_id: UUID, at: datetime) -> None:
        m.Key.objects.filter(id=key_id).update(last_used_at=at)

    def revoke_all(self, account_id: UUID, at: datetime) -> None:
        m.Key.objects.filter(account_id=account_id, revoked_at__isnull=True).update(revoked_at=at)


@plugin("django")
class DjangoStore(Store):
    accounts = Accounts()
    keys = Keys()
