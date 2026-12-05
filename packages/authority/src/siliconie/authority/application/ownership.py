"""Ownership as a relationship (D10, D11): who owns a record, who else holds a relation to it, and the record
above it. Packages declare what each relation grants with the kernel's ``Relation``; authority keeps the facts.

A relation other than owner is given by a link, to a person, to everyone holding a role in the record's place,
or to every member of a place at or inside the record's. A record may sit under a parent record, of any type,
in its own place or one above; relations declared ``from_parent`` come down from it."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import ConfigurationError, Context, NotFound, new_id
from siliconie.kernel.relations import relations
from siliconie.kernel.settings import resolve

from siliconie.container.interface import api as containers

from ..domain import rules
from ..domain.entities import COLLABORATOR, HELD, MEMBERS, OWNED, PERSON, ROLE, Link, Relationship
from ..domain.errors import Blocked, Rejected
from .events import OwnershipTransferred
from . import roles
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


def _id(subject: Any) -> UUID:
    try:
        return UUID(str(subject))
    except ValueError:
        raise Rejected("subject", "invalid") from None


def _subject(r: Relationship, kind: str, subject: Any) -> str:
    """Check who a relation is given to, and spell their id one way."""
    if kind == PERSON:
        person = _id(subject)
        _member(person, r.container_id)
        return str(person)
    if kind == ROLE:
        roles.by_code(str(subject), ref(r.container_id))
        return str(subject)
    if kind == MEMBERS:
        place = _id(subject)
        if r.container_id not in ref(place).path:
            raise Blocked("not_inside", "Only the members of the record's place, or of one inside it, can have it.")
        return str(place)
    return str(subject)


def grant(ctx: Context, resource: str, resource_id: str, relation: str, kind: str, subject: Any) -> Link:
    """Give a relation to a record. Giving it again changes nothing."""
    r = get(resource, resource_id)
    with refusals():
        rules.check_link(relations.of(resource), relation, kind, len(store().links.of_record(r.id)))
        subject = _subject(r, kind, subject)
    found = store().links.find(r.id, relation, kind, subject)
    if found is not None:
        return found
    link = Link(id=new_id(), record_id=r.id, container_id=r.container_id, relation=relation, subject_kind=kind,
                subject_id=subject, created_by=None if ctx.actor.system else ctx.actor.id, created_at=now())
    if not store().links.add(link):
        return store().links.find(r.id, relation, kind, subject)
    ctx.changed("relations", resource=r.id)
    return link


def revoke(ctx: Context, resource: str, resource_id: str, relation: str, kind: str, subject: Any) -> bool:
    r = get(resource, resource_id)
    found = store().links.find(r.id, relation, kind, str(subject))
    if found is None:
        return False
    store().links.delete(found.id)
    ctx.changed("relations", resource=r.id)
    return True


def revoke_link(ctx: Context, r: Relationship, link_id: UUID) -> None:
    found = store().links.get(link_id)
    if found is None or found.record_id != r.id:
        raise NotFound(code="link_not_found")
    store().links.delete(found.id)
    ctx.changed("relations", resource=r.id)


def collaborate(ctx: Context, resource: str, resource_id: str, person: UUID, *, add: bool = True) -> Relationship:
    """The collaborator relation, given to one person or taken back."""
    if add:
        grant(ctx, resource, resource_id, COLLABORATOR, PERSON, person)
    else:
        revoke(ctx, resource, resource_id, COLLABORATOR, PERSON, person)
    return get(resource, resource_id)


def chain(r: Relationship) -> list[Relationship]:
    """The records above this one, nearest first, as far as the rules let them go."""
    out, seen, at = [], {r.id}, r
    while at.parent and len(out) <= rules.MAX_DEPTH:
        above = store().relationships.get(*at.parent)
        if above is None or above.id in seen:
            break
        out.append(above)
        seen.add(above.id)
        at = above
    return out


def set_parent(ctx: Context, resource: str, resource_id: str, parent_resource: str = "",
               parent_id: str = "") -> Relationship:
    """Put a record under another, in its own place or one above, or (with no parent) take it out."""
    r = get(resource, resource_id)
    if parent_resource:
        above = get(parent_resource, str(parent_id))
        with refusals():
            if above.container_id not in ref(r.container_id).path:
                raise Blocked("parent_elsewhere", "A record can only sit under one in its own place or above it.")
            rules.check_parent(r, [above, *chain(above)])
    r.parent_resource, r.parent_id = (parent_resource, str(parent_id)) if parent_resource else ("", "")
    r.changed_at = now()
    store().relationships.save(r)
    ctx.changed("relations", resource=r.id)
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
    return count + store().links.remove_person(person, container_id)


def account_closed(person: UUID) -> None:
    store().links.remove_person(person, None)
    at = now()
    for r in store().relationships.involving(person, None):
        if rules.departed(r, person, HELD, at):
            r.changed_at = at
            store().relationships.save(r)
