"""The Django store: identity's repositories on its own tables. Records cross into the application as the
domain's dataclasses, whose field names are the models' column names."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import fields
from datetime import datetime
from typing import Any
from uuid import UUID

from django.db import IntegrityError, transaction
from django.db.models import Q

from siliconie.actor.interface import api as actors
from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


class _Repository:
    model: Any
    entity: Any

    def _record(self, row: Any) -> Any:
        return self.entity(**{f.name: getattr(row, f.name) for f in fields(self.entity)})

    def _one(self, rows: Any) -> Any:
        row = rows.first()
        return None if row is None else self._record(row)

    def _all(self, rows: Any) -> list[Any]:
        return [self._record(row) for row in rows]

    @staticmethod
    def _values(record: Any) -> dict[str, Any]:
        return {f.name: getattr(record, f.name) for f in fields(record) if f.name != "id"}

    def add(self, record: Any) -> None:
        self.model.objects.create(id=record.id, **self._values(record))

    def save(self, record: Any) -> None:
        self.model.objects.filter(id=record.id).update(**self._values(record))


# People, handles and represented actors live on the actor base: the record every kind of actor shares (name,
# picture, status), one handle namespace, and organisations standing for things. Identity keeps a person's own
# fields (locale, time zone, when the account closed) in its table, keyed by the same id, and reaches the base
# only through actor's interface.

_PERSON_OWN = ("locale", "time_zone", "created_at", "closed_at")


def _person(row: Any, base: Any) -> e.Person:
    shared = {"display_name": base.display_name, "avatar_file_id": base.avatar, "status": base.status} if base else {}
    return e.Person(id=row.id, **{f: getattr(row, f) for f in _PERSON_OWN}, **shared)


class People:
    def get(self, person_id: UUID) -> e.Person | None:
        return next(iter(self.many([person_id])), None)

    def many(self, person_ids: Iterable[UUID]) -> list[e.Person]:
        rows = list(m.Person.objects.filter(id__in=list(person_ids)))
        bases = actors.actors([r.id for r in rows]) if rows else {}
        return [_person(r, bases.get(r.id)) for r in rows]

    def page(self, after: str | None, limit: int, *, status: str | None = None,
             text: str | None = None) -> list[e.Person]:
        rows = m.Person.objects.all()
        if status:
            rows = rows.filter(id__in=actors.matching(e.PERSON, status=status))
        if text:
            start = text.strip().lower()
            rows = rows.filter(Q(id__in=actors.matching(e.PERSON, text=text.strip()))
                               | Q(identifiers__value__startswith=start)).distinct()
        if after:
            rows = rows.filter(id__gt=after)
        found = list(rows.order_by("id")[:limit])
        bases = actors.actors([r.id for r in found]) if found else {}
        return [_person(r, bases.get(r.id)) for r in found]

    def add(self, person: e.Person) -> None:
        actors.create(e.PERSON, person.display_name, actor_id=person.id, avatar=person.avatar_file_id,
                      status=person.status, created_at=person.created_at)
        m.Person.objects.create(id=person.id, **{f: getattr(person, f) for f in _PERSON_OWN})

    def save(self, person: e.Person) -> None:
        m.Person.objects.filter(id=person.id).update(**{f: getattr(person, f) for f in _PERSON_OWN})
        actors.sync(person.id, display_name=person.display_name, avatar=person.avatar_file_id,
                    status=person.status)


def _owner_kind(kind: str) -> str:
    return e.PERSON if kind == e.PERSON else e.REPRESENTED


class Handles:
    """Handles are the actor base's, one namespace for every kind. ``owner_kind`` stays in identity's protocol:
    "person" for people, "represented" for the actors that stand for things."""

    def owner(self, handle: str) -> tuple[str, UUID] | None:
        held = actors.holder_of(handle)
        return None if held is None else (_owner_kind(held.kind), held.id)

    def of(self, owner_kind: str, owner_id: UUID) -> str | None:
        return actors.handles([owner_id]).get(owner_id)

    def of_many(self, owner_kind: str, owner_ids: Iterable[UUID]) -> dict[UUID, str]:
        return actors.handles(owner_ids)

    def claim(self, handle: str, owner_kind: str, owner_id: UUID, at: datetime) -> bool:
        return actors.claim_handle(owner_id, handle)

    def release(self, owner_kind: str, owner_id: UUID) -> None:
        actors.release_handle(owner_id)


def _represented(found: Any) -> e.RepresentedActor:
    return e.RepresentedActor(id=found.id, kind=found.represents_kind or "", represents=found.represents or "",
                              display_name=found.display_name, created_at=found.created_at,
                              avatar_file_id=found.avatar, status=found.status)


class RepresentedActors:
    """Actors that stand for things are the actor base's organisations."""

    def get(self, actor_id: UUID) -> e.RepresentedActor | None:
        return next(iter(self.many([actor_id])), None)

    def many(self, actor_ids: Iterable[UUID]) -> list[e.RepresentedActor]:
        return [_represented(a) for a in actors.actors(actor_ids).values()
                if a.kind == actors.ORGANISATION and a.represents_kind]

    def find(self, kind: str, represents: str) -> e.RepresentedActor | None:
        found = actors.represented(kind, represents)
        return None if found is None else _represented(found)

    def add_once(self, actor: e.RepresentedActor) -> tuple[e.RepresentedActor, bool]:
        found = self.find(actor.kind, actor.represents)
        if found is not None:
            return found, False
        made = actors.represent(actor.kind, actor.represents, actor.display_name)
        return _represented(made), True

    def save(self, actor: e.RepresentedActor) -> None:
        actors.sync(actor.id, display_name=actor.display_name, avatar=actor.avatar_file_id, status=actor.status)


class Identifiers(_Repository):
    model, entity = m.Identifier, e.Identifier

    def find(self, value: str, *, verified: bool = False) -> e.Identifier | None:
        rows = m.Identifier.objects.filter(value=value)
        return self._one(rows.filter(verified_at__isnull=False) if verified else rows)

    def get(self, identifier_id: UUID, person_id: UUID | None = None) -> e.Identifier | None:
        rows = m.Identifier.objects.filter(id=identifier_id)
        return self._one(rows.filter(person_id=person_id) if person_id else rows)

    def of(self, person_id: UUID, *, kind: str | None = None, verified: bool = False) -> list[e.Identifier]:
        rows = m.Identifier.objects.filter(person_id=person_id)
        if kind:
            rows = rows.filter(kind=kind)
        if verified:
            rows = rows.filter(verified_at__isnull=False)
        return self._all(rows.order_by("created_at", "id"))

    def remove(self, identifier_id: UUID) -> None:
        m.Identifier.objects.filter(id=identifier_id).delete()

    def remove_all(self, person_id: UUID) -> None:
        m.Identifier.objects.filter(person_id=person_id).delete()


class Credentials(_Repository):
    model, entity = m.Credential, e.Credential

    def get(self, person_id: UUID, method: str, *, confirmed: bool | None = True) -> e.Credential | None:
        rows = m.Credential.objects.filter(person_id=person_id, method=method)
        return self._one(rows if confirmed is None else rows.filter(confirmed=confirmed))

    def methods(self, person_id: UUID, *, unconfirmed: bool = False) -> list[str]:
        rows = m.Credential.objects.filter(person_id=person_id)
        if not unconfirmed:
            rows = rows.filter(confirmed=True)
        return sorted(rows.values_list("method", flat=True))

    def put(self, credential: e.Credential) -> None:
        values = self._values(credential)
        row, _created = m.Credential.objects.update_or_create(
            person_id=values.pop("person_id"), method=values.pop("method"), defaults=values,
            create_defaults={"id": credential.id, **values})
        credential.id = row.id

    def remove(self, person_id: UUID, methods: Iterable[str], *, confirmed: bool | None = None) -> int:
        rows = m.Credential.objects.filter(person_id=person_id, method__in=list(methods))
        if confirmed is not None:
            rows = rows.filter(confirmed=confirmed)
        deleted, _by_model = rows.delete()
        return deleted

    def remove_all(self, person_id: UUID) -> None:
        m.Credential.objects.filter(person_id=person_id).delete()


class Links(_Repository):
    model, entity = m.Link, e.Link

    def find(self, issuer: str, subject: str) -> e.Link | None:
        return self._one(m.Link.objects.filter(issuer=issuer, subject=subject))

    def of(self, person_id: UUID) -> list[e.Link]:
        return self._all(m.Link.objects.filter(person_id=person_id).order_by("created_at", "id"))

    def remove(self, link_id: UUID, person_id: UUID) -> bool:
        deleted, _by_model = m.Link.objects.filter(id=link_id, person_id=person_id).delete()
        return bool(deleted)

    def remove_all(self, person_id: UUID) -> None:
        m.Link.objects.filter(person_id=person_id).delete()


class Challenges(_Repository):
    model, entity = m.Challenge, e.Challenge

    def get(self, challenge_id: UUID, purposes: Iterable[str]) -> e.Challenge | None:
        return self._one(m.Challenge.objects.filter(id=challenge_id, purpose__in=list(purposes),
                                                    used_at__isnull=True))


class Sessions(_Repository):
    model, entity = m.Session, e.Session

    def _open(self) -> Any:
        return m.Session.objects.filter(ended_at__isnull=True)

    def by_token(self, token_hash: str) -> e.Session | None:
        return self._one(self._open().filter(token_hash=token_hash))

    def get(self, session_id: UUID, person_id: UUID | None = None) -> e.Session | None:
        rows = self._open().filter(id=session_id)
        return self._one(rows.filter(person_id=person_id) if person_id else rows)

    def touch(self, session_id: UUID, at: datetime) -> None:
        m.Session.objects.filter(id=session_id).update(last_seen_at=at)

    def end(self, person_id: UUID, at: datetime, *, only: UUID | None = None, keep: UUID | None = None) -> int:
        rows = self._open().filter(person_id=person_id)
        if only is not None:
            rows = rows.filter(id=only)
        if keep is not None:
            rows = rows.exclude(id=keep)
        return rows.update(ended_at=at)

    def current(self, person_id: UUID, at: datetime) -> list[e.Session]:
        return self._all(self._open().filter(person_id=person_id, expires_at__gt=at).order_by("-created_at"))

    def of(self, person_id: UUID) -> list[e.Session]:
        return self._all(m.Session.objects.filter(person_id=person_id).order_by("created_at"))

    def seen(self, person_id: UUID, *, since: datetime, other_than: UUID, device: str | None = None) -> bool:
        rows = m.Session.objects.filter(person_id=person_id, created_at__gte=since).exclude(id=other_than)
        return (rows.filter(device=device) if device is not None else rows).exists()

    def remove_all(self, person_id: UUID) -> None:
        m.Session.objects.filter(person_id=person_id).delete()


class ServiceAccounts(_Repository):
    """A service account is also an actor of kind ``service``, with the same id, so whatever it does is
    attributed to an actor like any other."""

    model, entity = m.ServiceAccount, e.ServiceAccount

    def add(self, record: e.ServiceAccount) -> None:
        actors.create("service", record.name, actor_id=record.id, created_at=record.created_at)
        super().add(record)

    def save(self, record: e.ServiceAccount) -> None:
        super().save(record)
        actors.sync(record.id, display_name=record.name,
                    status="locked" if record.disabled_at is not None else "active")

    def get(self, account_id: UUID, container_id: UUID | None = None) -> e.ServiceAccount | None:
        rows = m.ServiceAccount.objects.filter(id=account_id)
        return self._one(rows.filter(container_id=container_id) if container_id else rows)

    def of(self, container_id: UUID) -> list[e.ServiceAccount]:
        return self._all(m.ServiceAccount.objects.filter(container_id=container_id).order_by("id"))


class ApiKeys(_Repository):
    model, entity = m.ApiKey, e.ApiKey

    def by_hash(self, key_hash: str) -> e.ApiKey | None:
        return self._one(m.ApiKey.objects.filter(key_hash=key_hash, revoked_at__isnull=True))

    def get(self, key_id: UUID, container_id: UUID | None = None) -> e.ApiKey | None:
        rows = m.ApiKey.objects.filter(id=key_id)
        return self._one(rows.filter(service_account__container_id=container_id) if container_id else rows)

    def of(self, account_id: UUID) -> list[e.ApiKey]:
        return self._all(m.ApiKey.objects.filter(service_account_id=account_id).order_by("id"))

    def touch(self, key_id: UUID, at: datetime) -> None:
        m.ApiKey.objects.filter(id=key_id).update(last_used_at=at)

    def revoke_all(self, account_id: UUID, at: datetime) -> None:
        m.ApiKey.objects.filter(service_account_id=account_id, revoked_at__isnull=True).update(revoked_at=at)


class PersonalTokens(_Repository):
    model, entity = m.PersonalToken, e.PersonalToken

    def by_hash(self, key_hash: str) -> e.PersonalToken | None:
        return self._one(m.PersonalToken.objects.filter(key_hash=key_hash, revoked_at__isnull=True))

    def get(self, token_id: UUID, person_id: UUID | None = None) -> e.PersonalToken | None:
        rows = m.PersonalToken.objects.filter(id=token_id)
        return self._one(rows.filter(person_id=person_id) if person_id else rows)

    def of(self, person_id: UUID) -> list[e.PersonalToken]:
        return self._all(m.PersonalToken.objects.filter(person_id=person_id).order_by("-created_at"))

    def touch(self, token_id: UUID, at: datetime) -> None:
        m.PersonalToken.objects.filter(id=token_id).update(last_used_at=at)

    def revoke_all(self, person_id: UUID, at: datetime) -> int:
        return m.PersonalToken.objects.filter(person_id=person_id, revoked_at__isnull=True).update(revoked_at=at)

    def remove_all(self, person_id: UUID) -> None:
        m.PersonalToken.objects.filter(person_id=person_id).delete()


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.people = People()
        self.handles = Handles()
        self.actors = RepresentedActors()
        self.identifiers = Identifiers()
        self.credentials = Credentials()
        self.links = Links()
        self.challenges = Challenges()
        self.sessions = Sessions()
        self.service_accounts = ServiceAccounts()
        self.api_keys = ApiKeys()
        self.personal_tokens = PersonalTokens()
