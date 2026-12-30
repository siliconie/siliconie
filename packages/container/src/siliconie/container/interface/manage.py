"""Operations for a container's administrators (the ``manage`` audience), run in the container they manage: its
profile, the containers inside it, its members, invitations and requests to join."""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Forbidden, NotFound, Page, allowed, command, page_of, query

from siliconie.identity.interface import api as identity

from ..application import containers, directory, invitations, members, requests, templates
from ..application.ports import store
from . import shapes

MANAGE = ["manage"]
UPDATE, CHILDREN = "container.update", "container.child.manage"
MEMBERS_READ, MEMBERS = "container.member.read", "container.member.manage"
INVITATIONS, REQUESTS = "container.invitation.manage", "container.join_request.manage"
PERMISSIONS = [UPDATE, CHILDREN, MEMBERS_READ, MEMBERS, INVITATIONS, REQUESTS]


def _here(ctx: Context):
    return containers.get(ctx.container.id)


def _child(ctx: Context, child_id: UUID):
    found = store().containers.get(child_id)
    if found is None or found.parent_id != ctx.container.id:
        raise NotFound(code="container_not_found")
    return found


@dataclass
class Update:
    name: str | None = None
    display_name: str | None = None
    description: str | None = None
    visibility: str | None = None
    slug: str | None = None
    avatar_file_id: UUID | None = None
    metadata: dict[str, Any] | None = None
    version: int | None = None


@command("container.update", permission=UPDATE, audiences=MANAGE)
def update(ctx: Context, data: Update) -> dict[str, Any]:
    """Change this container's profile. With ``version``, refused when someone changed it since."""
    changes = {k: v for k, v in dataclasses.asdict(data).items() if k != "version"}
    return shapes.container(containers.update(ctx, _here(ctx), changes, version=data.version))


@dataclass
class NewChild:
    kind: str
    name: str
    slug: str = ""
    visibility: str = "protected"
    description: str = ""


@command("container.child.create", permission=CHILDREN, audiences=MANAGE)
def create_child(ctx: Context, data: NewChild) -> dict[str, Any]:
    """Make a container inside this one."""
    return shapes.container(containers.create(ctx, kind=data.kind, name=data.name, parent=_here(ctx),
                                              slug=data.slug, visibility=data.visibility,
                                              description=data.description, creator=ctx.actor.id))


@dataclass
class Children(Page):
    status: str = ""


@query("container.child.list", permission=CHILDREN, audiences=MANAGE)
def list_children(ctx: Context, data: Children) -> dict[str, Any]:
    """Every container inside this one, whatever its visibility."""
    statuses = [data.status] if data.status else []

    def fetch(after, limit):
        return store().containers.children(ctx.container.id, after, limit, statuses=statuses)

    return page_of(ctx, fetch, data, shapes.brief)


@dataclass
class ChildId:
    id: UUID


def _status(action: str):
    @command(f"container.child.{action}", permission=CHILDREN, audiences=MANAGE)
    def change(ctx: Context, data: ChildId) -> dict[str, Any]:
        return shapes.brief(containers.change_status(ctx, _child(ctx, data.id), action))

    change.__name__ = change.__qualname__ = f"{action}_child"
    change.__doc__ = {"suspend": "Suspend a container inside this one: nothing can be done in it until restored.",
                      "archive": "Archive a container inside this one.",
                      "restore": "Make a suspended or archived container inside this one active again."}[action]
    return change


suspend_child, archive_child, restore_child = _status("suspend"), _status("archive"), _status("restore")


@dataclass
class MoveChild:
    id: UUID
    parent: UUID


@command("container.child.move", permission=CHILDREN, audiences=MANAGE)
def move_child(ctx: Context, data: MoveChild) -> dict[str, Any]:
    """Move a container inside this one under another container you also manage."""
    target = containers.get(data.parent)
    there = directory.ref_of(list(target.path))
    if there is None or not allowed(dataclasses.replace(ctx, container=there), CHILDREN):
        raise Forbidden(code="not_your_container")
    return shapes.brief(containers.move(ctx, _child(ctx, data.id), target))


@dataclass
class Members(Page):
    status: str = ""


@query("container.member.list", permission=MEMBERS_READ, audiences=MANAGE)
def list_members(ctx: Context, data: Members) -> dict[str, Any]:
    """This container's members, with their names."""
    def fetch(after, limit):
        return store().memberships.of_container(ctx.container.id, after, limit, status=data.status)

    return _named(page_of(ctx, fetch, data, shapes.membership), "member")


@dataclass
class AddMember:
    person: UUID
    roles: list[str] = field(default_factory=list)


@command("container.member.add", permission=MEMBERS, audiences=MANAGE)
def add_member(ctx: Context, data: AddMember) -> dict[str, Any]:
    """Add a person directly, without an invitation."""
    return shapes.membership(members.add(ctx, _here(ctx), data.person, data.roles))


@dataclass
class MemberId:
    member: UUID


def _member(action: str):
    @command(f"container.member.{action}", permission=MEMBERS, audiences=MANAGE)
    def change(ctx: Context, data: MemberId) -> dict[str, Any]:
        return shapes.membership(members.change(ctx, _here(ctx), data.member, action))

    change.__name__ = change.__qualname__ = f"{action}_member"
    change.__doc__ = {"suspend": "Suspend a member: they keep their place but cannot act here.",
                      "restore": "Restore a suspended member.",
                      "remove": "Remove a member. They can come back only by invitation or by being added."}[action]
    return change


suspend_member, restore_member, remove_member = _member("suspend"), _member("restore"), _member("remove")


@dataclass
class NewInvitation:
    type: str
    email: str = ""
    invitee: UUID | None = None
    handle: str = ""
    roles: list[str] = field(default_factory=list)
    max_uses: int | None = 1
    days: int | None = None


@command("container.invitation.create", permission=INVITATIONS, audiences=MANAGE)
def create_invitation(ctx: Context, data: NewInvitation) -> dict[str, Any]:
    """Invite people. Answers with the invitation's code, once, and its link where the platform set one
    (container.invitation.link), so the one inviting can copy or share it. An email invitation's code goes by
    email too, and opens only for that email address."""
    inv, code = invitations.create(ctx, _here(ctx), type=data.type, email=data.email, invitee=data.invitee,
                                   handle=data.handle, roles=data.roles, max_uses=data.max_uses, days=data.days)
    return {**shapes.invitation(inv), "code": code, "link": invitations.join_link(_here(ctx), code)}


@dataclass
class Invitations(Page):
    status: str = ""


@query("container.invitation.list", permission=INVITATIONS, audiences=MANAGE)
def list_invitations(ctx: Context, data: Invitations) -> dict[str, Any]:
    def fetch(after, limit):
        return store().invitations.of_container(ctx.container.id, after, limit, status=data.status)

    page = page_of(ctx, fetch, data, shapes.invitation)
    names = identity.actors([i["invitee"] for i in page["items"] if i["invitee"]])
    for item in page["items"]:
        who = names.get(item["invitee"]) if item["invitee"] else None
        item["invitee_name"] = who.display_name if who else ""
        item["invitee_handle"] = who.handle if who else None
    return page


@dataclass
class InvitationId:
    id: UUID


@command("container.invitation.cancel", permission=INVITATIONS, audiences=MANAGE)
def cancel_invitation(ctx: Context, data: InvitationId) -> dict[str, Any]:
    """Cancel an invitation: its code stops working."""
    return shapes.invitation(invitations.cancel(ctx, _here(ctx), data.id))


@dataclass
class Requests(Page):
    status: str = "pending"


@query("container.join_request.list", permission=REQUESTS, audiences=MANAGE)
def list_requests(ctx: Context, data: Requests) -> dict[str, Any]:
    """Requests to join this container, with the names of the people asking."""
    def fetch(after, limit):
        return store().requests.of_container(ctx.container.id, after, limit, status=data.status)

    return _named(page_of(ctx, fetch, data, shapes.join_request), "person")


def _named(page: dict[str, Any], key: str) -> dict[str, Any]:
    """Each item with the name and handle of the person ``key`` names."""
    names = identity.actors([item[key] for item in page["items"]])
    for item in page["items"]:
        who = names.get(item[key])
        item["name"] = who.display_name if who else ""
        item["handle"] = who.handle if who else None
    return page


@dataclass
class RequestId:
    id: UUID


@command("container.join_request.approve", permission=REQUESTS, audiences=MANAGE)
def approve_request(ctx: Context, data: RequestId) -> dict[str, Any]:
    return shapes.join_request(requests.decide(ctx, _here(ctx), data.id, True))


@command("container.join_request.reject", permission=REQUESTS, audiences=MANAGE)
def reject_request(ctx: Context, data: RequestId) -> dict[str, Any]:
    return shapes.join_request(requests.decide(ctx, _here(ctx), data.id, False))


@dataclass
class BuildHere:
    code: str
    name: str = ""
    slug: str = ""
    note: str = ""  # for platform staff, when the template needs their approval


@command("container.template.build_here", permission=CHILDREN, audiences=MANAGE)
def build_here(ctx: Context, data: BuildHere) -> dict[str, Any]:
    """Build a template's tree inside this container."""
    return templates.build(ctx, data.code, name=data.name, slug=data.slug, parent=_here(ctx), note=data.note)


OPERATIONS = [update, create_child, list_children, suspend_child, archive_child, restore_child, move_child,
              list_members, add_member, suspend_member, restore_member, remove_member, create_invitation,
              list_invitations, cancel_invitation, list_requests, approve_request, reject_request, build_here]
