"""Operations for platform staff (the ``platform`` audience), run at the root: platform roles, roles in any
container, entitlements, and explaining a decision."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, in_language, query

from ..application import access, assignments, crossings, entitlements, roles
from ..application.catalogue import by_package as catalogue_by_package
from ..application.ports import ref, store
from . import shapes

PLATFORM = ["platform"]
READ, MANAGE = "authority.platform.read", "authority.platform.manage"
ENTITLEMENTS, EXPLAIN = "authority.entitlement.manage", "authority.access.explain"
CROSS, CROSSINGS = "authority.crossing.open", "authority.crossing.read"
PERMISSIONS = [READ, MANAGE, ENTITLEMENTS, EXPLAIN, CROSS, CROSSINGS]


def _names(found: list) -> dict:
    from siliconie.identity.interface import api as identity

    return identity.actors({c.person_id for c in found})


@dataclass
class OpenCrossing:
    container: UUID
    reason: str
    minutes: int = 60


@command("authority.crossing.open", permission=CROSS, audiences=PLATFORM)
def open_crossing(ctx: Context, data: OpenCrossing) -> dict[str, Any]:
    """Open access to one place for a while (at most four hours), saying why. Staff roles that reach into places
    count there only while it is open; the place's owners are told, and every call made there is audited."""
    found = crossings.open_(ctx, data.container, data.reason, data.minutes)
    return shapes.crossing(found, crossings.now(), _names([found]))


@dataclass
class CrossingRef:
    id: UUID


@command("authority.crossing.close", permission=CROSS, audiences=PLATFORM)
def close_crossing(ctx: Context, data: CrossingRef) -> dict[str, Any]:
    """Close access opened before. Super administrators may close anyone's."""
    anyone = access.decide(ctx, MANAGE)
    found = crossings.close(ctx, data.id, anyone=bool(anyone and anyone.allowed))
    return shapes.crossing(found, crossings.now(), _names([found]))


@dataclass
class Crossings:
    open: bool = False  # only those open now
    mine: bool = False  # only one's own
    limit: int = 100


@query("authority.crossing.list", permission=CROSSINGS, audiences=PLATFORM)
def list_crossings(ctx: Context, data: Crossings) -> dict[str, Any]:
    """Access staff opened to places, newest first."""
    at = crossings.now()
    found = store().crossings.latest(max(1, min(data.limit, 500)), open_at=at if data.open else None,
                                     person_id=ctx.actor.id if data.mine else None)
    names = _names(found)
    return {"items": [shapes.crossing(c, at, names) for c in found], "required": access.crossing_required()}


@query("authority.platform.role.list", permission=READ, audiences=PLATFORM)
def list_platform_roles(ctx: Context) -> dict[str, Any]:
    """The platform roles, as the packages suggest them and with what platform admins added."""
    return {"items": [shapes.role(r) for r in store().roles.platform()]}


@dataclass
class PlatformRoleChange:
    id: UUID
    label: str | None = None
    add: list[str] = field(default_factory=list)
    remove: list[str] = field(default_factory=list)


@command("authority.platform.role.update", permission=MANAGE, audiences=PLATFORM)
def update_platform_role(ctx: Context, data: PlatformRoleChange) -> dict[str, Any]:
    """Add permissions to a platform role, or take back ones added before. Suggested permissions stay."""
    return shapes.role(roles.change_platform(ctx, data.id, label=data.label, add=data.add, remove=data.remove))


@command("authority.platform.role.sync", permission=MANAGE, audiences=PLATFORM)
def sync_roles(ctx: Context) -> dict[str, Any]:
    """Write the platform roles again from what the installed packages suggest."""
    return {"roles": roles.sync()}


@dataclass
class In:
    container: UUID
    person: UUID | None = None


@query("authority.platform.assignment.list", permission=READ, audiences=PLATFORM)
def list_anywhere(ctx: Context, data: In) -> dict[str, Any]:
    """Who holds which role in any container (the first 500)."""
    found = store().assignments.of_container(data.container, None, 500, person_id=data.person)
    by_id = store().roles.many({a.role_id for a in found})
    return {"items": [shapes.assignment(a, by_id) for a in found]}


@dataclass
class GrantAnywhere:
    container: UUID
    person: UUID
    role: str
    effective_from: datetime | None = None
    effective_until: datetime | None = None
    reason: str = ""


@command("authority.platform.assignment.grant", permission=MANAGE, audiences=PLATFORM)
def grant_anywhere(ctx: Context, data: GrantAnywhere) -> dict[str, Any]:
    """Give a member of any container a role there. Escalation rules apply as they do inside it."""
    where = ref(data.container)
    role = roles.by_code(data.role, where)
    a = assignments.grant(ctx, data.person, where, role, start=data.effective_from, until=data.effective_until,
                          reason=data.reason)
    return shapes.assignment(a, {role.id: role})


@dataclass
class InviteStaff:
    who: str
    role: str
    display_name: str = ""
    effective_until: datetime | None = None


@command("authority.platform.staff.invite", permission=MANAGE, audiences=PLATFORM)
def invite_staff(ctx: Context, data: InviteStaff) -> dict[str, Any]:
    """Give someone a role in running the platform, whether or not they belong to it yet. ``who`` is the email
    address, phone number or @handle of someone who has an account; with a ``display_name`` and an email
    address, an account is made for someone who has none and they are emailed that they can sign in. They are
    made a member of the platform if they are not one, and told about the role. Escalation rules apply."""
    from siliconie.container.interface import api as containers
    from siliconie.identity.interface import api as identity
    from siliconie.kernel import Invalid

    who = (data.who or "").strip()
    if not 1 <= len(who) <= 200:
        raise Invalid(fields={"who": "required"})
    person = identity.person_with(who)
    created = False
    if person is None:
        if not data.display_name.strip() or "@" not in who or who.startswith("@"):
            raise Invalid(fields={"who": "not_signed_up"})
        person, created = identity.invite_person(ctx, who, data.display_name.strip())
    top = containers.root()
    if top is None:
        raise Invalid(fields={"who": "no_platform"})
    where = ref(top.id)
    role = roles.by_code(data.role, where)
    admitted = containers.admit(ctx, top.id, person)
    a = assignments.grant(ctx, person, where, role, until=data.effective_until, reason="Invited to run the platform")
    return {**shapes.assignment(a, {role.id: role}), "created": created, "admitted": admitted}


@dataclass
class ChangeAnywhere:
    id: UUID
    action: str  # revoke, suspend or restore
    reason: str = ""


@command("authority.platform.assignment.change", permission=MANAGE, audiences=PLATFORM)
def change_anywhere(ctx: Context, data: ChangeAnywhere) -> dict[str, Any]:
    from siliconie.kernel import Invalid

    if data.action not in ("revoke", "suspend", "restore"):
        raise Invalid(fields={"action": "invalid"})
    a = assignments.get(data.id)
    a = assignments.change(ctx, a, data.action, reason=data.reason, where=ref(a.container_id))
    return shapes.assignment(a, store().roles.many([a.role_id]))


@dataclass
class ContainerRefInput:
    container: UUID


@query("authority.entitlement.get", permission=ENTITLEMENTS, audiences=PLATFORM)
def get_entitlements(ctx: Context, data: ContainerRefInput) -> dict[str, Any]:
    """A container's own entitlement keys, and those it inherits."""
    return {"own": entitlements.own(data.container), "effective": sorted(entitlements.keys(ref(data.container))),
            "inside": entitlements.inside(data.container)}


@dataclass
class SetEntitlements:
    container: UUID
    keys: list[str] = field(default_factory=list)


@command("authority.entitlement.set", permission=ENTITLEMENTS, audiences=PLATFORM)
def set_entitlements(ctx: Context, data: SetEntitlements) -> dict[str, Any]:
    ref(data.container)
    return {"own": entitlements.put(ctx, data.container, data.keys)}


@command("authority.entitlement.revoke", permission=ENTITLEMENTS, audiences=PLATFORM)
def revoke_entitlements(ctx: Context, data: SetEntitlements) -> dict[str, Any]:
    """Take packages back from a place and from every place inside it, such as the parts a template built."""
    ref(data.container)
    return {"changed": entitlements.revoke(ctx, data.container, data.keys), "own": entitlements.own(data.container)}


@dataclass
class Explain:
    person: UUID
    container: UUID
    permission: str


@query("authority.access.explain", permission=EXPLAIN, audiences=PLATFORM)
def explain(ctx: Context, data: Explain) -> dict[str, Any]:
    """Why a person may or may not use a permission in a container."""
    return access.explain(ctx, data.person, ref(data.container), data.permission)


@command("authority.assignment.expire", permission=MANAGE, internal=True)
def expire(ctx: Context) -> dict[str, Any]:
    """Mark assignments whose window closed. Run daily by the job the install command schedules."""
    return {"expired": assignments.expire_due(ctx)}


@query("authority.platform.permission.list", permission=READ, audiences=PLATFORM)
def list_permissions(ctx: Context) -> dict[str, Any]:
    """What each installed package lets people do, permission by permission, and which of them it suggests for
    every member: for choosing what members of a template's places may do without a role."""
    found = catalogue_by_package()
    for package in found:
        for row in package["permissions"]:
            row["label"] = in_language(ctx.locale, row["label"])
    return {"packages": found}


OPERATIONS = [list_permissions, list_platform_roles, update_platform_role, sync_roles, list_anywhere, grant_anywhere,
              invite_staff, change_anywhere, get_entitlements, set_entitlements, revoke_entitlements, explain, expire,
              open_crossing, close_crossing, list_crossings]
