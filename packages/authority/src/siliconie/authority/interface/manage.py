"""Operations for a container's administrators (the ``manage`` audience): its roles, who holds them, and who owns
its records."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query
from siliconie.kernel.relations import relations

from ..application import access, assignments, ownership, roles
from ..application.ports import store
from . import shapes

MANAGE = ["manage"]
ROLES_READ, ROLES = "authority.role.read", "authority.role.manage"
ASSIGNMENTS_READ, ASSIGNMENTS = "authority.assignment.read", "authority.assignment.manage"
OWNERSHIP = "authority.ownership.manage"
CROSSINGS = "authority.crossing.history"
PERMISSIONS = [ROLES_READ, ROLES, ASSIGNMENTS_READ, ASSIGNMENTS, OWNERSHIP, CROSSINGS]


@query("authority.crossing.history", permission=CROSSINGS, audiences=MANAGE)
def crossing_history(ctx: Context) -> dict[str, Any]:
    """When platform staff opened access to this place, who, why and for how long (the latest 100)."""
    from siliconie.identity.interface import api as identity

    from ..application.ports import now

    found = store().crossings.of_container(ctx.container.boundary, 100)
    names = identity.actors({c.person_id for c in found})
    return {"items": [shapes.crossing(c, now(), names) for c in found]}


@query("authority.role.list", permission=ROLES_READ, audiences=MANAGE)
def list_roles(ctx: Context) -> dict[str, Any]:
    """The roles that can be given here: the platform's, and those this container and its parents defined."""
    return {"items": [shapes.role(r) for r in roles.offered(ctx.container)]}


@dataclass
class NewRole:
    code: str
    label: str
    permissions: list[str] = field(default_factory=list)
    audience: str = "member"


@command("authority.role.create", permission=ROLES, audiences=MANAGE)
def create_role(ctx: Context, data: NewRole) -> dict[str, Any]:
    """Define a role for this container and those inside it. It can only hold permissions you hold."""
    return shapes.role(roles.create(ctx, ctx.container, code=data.code, label=data.label,
                                    permissions=data.permissions, audience=data.audience))


@dataclass
class RoleChange:
    id: UUID
    label: str | None = None
    permissions: list[str] | None = None


@command("authority.role.update", permission=ROLES, audiences=MANAGE)
def update_role(ctx: Context, data: RoleChange) -> dict[str, Any]:
    return shapes.role(roles.update(ctx, ctx.container, data.id, label=data.label, permissions=data.permissions))


@dataclass
class RoleRef:
    id: UUID


@command("authority.role.delete", permission=ROLES, audiences=MANAGE)
def delete_role(ctx: Context, data: RoleRef) -> dict[str, Any]:
    roles.delete(ctx, ctx.container, data.id)
    return {"deleted": True}


@dataclass
class Assignments(Page):
    person: UUID | None = None
    role: UUID | None = None


@query("authority.assignment.list", permission=ASSIGNMENTS_READ, audiences=MANAGE)
def list_assignments(ctx: Context, data: Assignments) -> dict[str, Any]:
    """Who holds which role in this container."""
    def fetch(after, limit):
        return store().assignments.of_container(ctx.container.id, after, limit, person_id=data.person,
                                                role_id=data.role)

    found = page_of(ctx, fetch, data)
    by_id = store().roles.many({a.role_id for a in found["items"]})
    found["items"] = [shapes.assignment(a, by_id) for a in found["items"]]
    return found


@dataclass
class Grant:
    person: UUID
    role: str  # the role's code
    effective_from: datetime | None = None
    effective_until: datetime | None = None
    reason: str = ""


@command("authority.assignment.grant", permission=ASSIGNMENTS, audiences=MANAGE)
def grant(ctx: Context, data: Grant) -> dict[str, Any]:
    """Give a member a role here, for good or for a time. You can only give what you hold."""
    role = roles.by_code(data.role, ctx.container)
    a = assignments.grant(ctx, data.person, ctx.container, role, start=data.effective_from,
                          until=data.effective_until, reason=data.reason)
    return shapes.assignment(a, {role.id: role})


@dataclass
class Change:
    id: UUID
    reason: str = ""


def _change(ctx: Context, data: Change, action: str) -> dict[str, Any]:
    a = assignments.get(data.id, ctx.container)
    a = assignments.change(ctx, a, action, reason=data.reason, where=ctx.container)
    return shapes.assignment(a, store().roles.many([a.role_id]))


@command("authority.assignment.revoke", permission=ASSIGNMENTS, audiences=MANAGE)
def revoke(ctx: Context, data: Change) -> dict[str, Any]:
    return _change(ctx, data, "revoke")


@command("authority.assignment.suspend", permission=ASSIGNMENTS, audiences=MANAGE)
def suspend(ctx: Context, data: Change) -> dict[str, Any]:
    return _change(ctx, data, "suspend")


@command("authority.assignment.restore", permission=ASSIGNMENTS, audiences=MANAGE)
def restore(ctx: Context, data: Change) -> dict[str, Any]:
    return _change(ctx, data, "restore")


@dataclass
class Person:
    person: UUID


@query("authority.access.of", permission=ASSIGNMENTS_READ, audiences=MANAGE)
def access_of(ctx: Context, data: Person) -> dict[str, Any]:
    """Every permission a person holds in this container."""
    return access.permissions_here(data.person, ctx.container, ctx.now)


@dataclass
class Records(Page):
    status: str = ""
    resource: str = ""


@query("authority.ownership.list", permission=OWNERSHIP, audiences=MANAGE)
def list_records(ctx: Context, data: Records) -> dict[str, Any]:
    """Who owns this container's records; with ``status`` "orphaned" or "container", those nobody owns."""
    def fetch(after, limit):
        return store().relationships.of_container(ctx.container.id, after, limit, status=data.status,
                                                  resource=data.resource)

    return page_of(ctx, fetch, data, shapes.relationship)


@dataclass
class Transfer:
    resource: str
    id: str
    to: UUID


def _here(ctx: Context, resource: str, resource_id: str):
    found = ownership.get(resource, resource_id)
    if found.container_id != ctx.container.id:
        from siliconie.kernel import NotFound

        raise NotFound(code="record_not_found")
    return found


@command("authority.ownership.transfer", permission=OWNERSHIP, audiences=MANAGE)
def transfer(ctx: Context, data: Transfer) -> dict[str, Any]:
    """Give a record of this container to another member."""
    _here(ctx, data.resource, data.id)
    return shapes.relationship(ownership.transfer(ctx, data.resource, data.id, data.to))


@dataclass
class Collaborator:
    resource: str
    id: str
    person: UUID
    add: bool = True


@command("authority.ownership.collaborator", permission=OWNERSHIP, audiences=MANAGE)
def collaborator(ctx: Context, data: Collaborator) -> dict[str, Any]:
    """Add or remove someone who works on a record with its owner."""
    _here(ctx, data.resource, data.id)
    return shapes.relationship(ownership.collaborate(ctx, data.resource, data.id, data.person, add=data.add))


@dataclass
class Record:
    resource: str
    id: str


@query("authority.relation.list", permission=OWNERSHIP, audiences=MANAGE)
def list_relations(ctx: Context, data: Record) -> dict[str, Any]:
    """A record of this container: its owner, the record above it, and who else holds which relation to it."""
    found = _here(ctx, data.resource, data.id)
    return {"record": shapes.relationship(found),
            "links": [shapes.link(x) for x in store().links.of_record(found.id)],
            "relations": sorted(relations.of(data.resource))}


@dataclass
class Give:
    resource: str
    id: str
    relation: str
    kind: str  # person, role or members
    subject: str  # the person's id, the role's code or the place's id


@command("authority.relation.grant", permission=OWNERSHIP, audiences=MANAGE)
def grant_relation(ctx: Context, data: Give) -> dict[str, Any]:
    """Give a relation to a record of this container: to a person, to everyone holding a role here, or to the
    members of this place or one inside it."""
    _here(ctx, data.resource, data.id)
    return shapes.link(ownership.grant(ctx, data.resource, data.id, data.relation, data.kind, data.subject))


@dataclass
class TakeBack:
    resource: str
    id: str
    link: UUID


@command("authority.relation.revoke", permission=OWNERSHIP, audiences=MANAGE)
def revoke_relation(ctx: Context, data: TakeBack) -> dict[str, Any]:
    """Take back a relation given on a record of this container."""
    ownership.revoke_link(ctx, _here(ctx, data.resource, data.id), data.link)
    return {"revoked": data.link}


@dataclass
class Parent:
    resource: str
    id: str
    parent_resource: str = ""
    parent_id: str = ""


@command("authority.relation.parent", permission=OWNERSHIP, audiences=MANAGE)
def set_parent(ctx: Context, data: Parent) -> dict[str, Any]:
    """Put a record of this container under another record, here or above; with no parent, take it out."""
    _here(ctx, data.resource, data.id)
    return shapes.relationship(ownership.set_parent(ctx, data.resource, data.id, data.parent_resource,
                                                    data.parent_id))


@dataclass
class HandOver:
    person: UUID
    stay: bool = False


@command("authority.owner.hand_over", permission=ASSIGNMENTS, audiences=MANAGE)
def hand_over(ctx: Context, data: HandOver) -> dict[str, Any]:
    """Make another member an owner here. Unless ``stay``, you stop being one at the same moment."""
    role = roles.by_code("owner", ctx.container)
    return shapes.assignment(assignments.hand_over(ctx, ctx.container, data.person, stay=data.stay),
                             {role.id: role})


OPERATIONS = [crossing_history, hand_over, list_roles, create_role, update_role, delete_role, list_assignments,
              grant, revoke, suspend, restore, access_of, list_records, transfer, collaborator, list_relations,
              grant_relation, revoke_relation, set_parent]
