"""Ownership as a relationship (D10, D11): who owns a record, and who works on it with them. Packages declare
what each relation grants with the kernel's ``Relation``; authority keeps the facts."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import ConfigurationError, Context, NotFound, new_id
from siliconie.kernel.relations import relations
from siliconie.kernel.settings import resolve

from siliconie.container.interface import api as containers

from ..domain import rules
from ..domain.entities import HELD, OWNED, Relationship
from ..domain.errors import Blocked
from .events import OwnershipTransferred
from .ports import now, ref, refusals, store


def _declared(resource: str) -> None:
    if not relations.of(resource):
        raise ConfigurationError(f"no installed package declares relations on {resource!r}")


def get(resource: str, resource_id: str) -> Relationship:
    found = store().relationships.get(resource, str(resource_id))
    if found is None:
        raise NotFound(code="record_not_found")
    return found


def claim(ctx: Context, resource: str, resource_id: str, owner: UUID | None = None) -> Relationship:
    """Record that a person (the caller, by default) owns a new record in the caller's container."""
    _declared(resource)
    owner = owner or (None if ctx.actor.system else ctx.actor.id)
    at = now()
    r = Relationship(id=new_id(), resource=resource, resource_id=str(resource_id), container_id=ctx.container.id,
                     owner_id=owner, status=OWNED if owner else HELD, created_at=at, changed_at=at)
    with refusals():
        if not store().relationships.add(r):
            raise Blocked("already_claimed", "This record already has an owner.")
    return r


def release(ctx: Context, resource: str, resource_id: str) -> None:
    """The record is gone: forget who owned it."""
    store().relationships.delete(resource, str(resource_id))


def _member(person: UUID, container_id: UUID) -> None:
    if not containers.is_member(person, container_id):
        raise Blocked("not_member", "Only members of the record's container can own it or work on it.")


def transfer(ctx: Context, resource: str, resource_id: str, to: UUID) -> Relationship:
    r = get(resource, resource_id)
    with refusals():
        _member(to, r.container_id)
        before = r.owner_id
        rules.transfer(r, to)
    r.changed_at = now()
    store().relationships.save(r)
    ctx.changed("owner", resource=r.id)
    ctx.emit(OwnershipTransferred(resource=resource, resource_id=str(resource_id), container=r.container_id,
                                  owner=to, previous_owner=before))
    return r


def collaborate(ctx: Context, resource: str, resource_id: str, person: UUID, *, add: bool = True) -> Relationship:
    r = get(resource, resource_id)
    with refusals():
        if add:
            _member(person, r.container_id)
            rules.add_collaborator(r, person)
        else:
            rules.remove_collaborator(r, person)
    r.changed_at = now()
    store().relationships.save(r)
    ctx.changed("collaborators", resource=r.id)
    return r


def departed(ctx: Context, container_id: UUID, person: UUID, *, policy: str | None = None) -> int:
    """A person left a container: apply authority.ownership.on_leave to what they owned there."""
    policy = policy or resolve("authority.ownership.on_leave", ref(container_id))
    at, count = now(), 0
    for r in store().relationships.involving(person, container_id):
        if rules.departed(r, person, policy, at):
            r.changed_at = at
            store().relationships.save(r)
            count += 1
    return count


def account_closed(person: UUID) -> None:
    at = now()
    for r in store().relationships.involving(person, None):
        if rules.departed(r, person, HELD, at):
            r.changed_at = at
            store().relationships.save(r)
