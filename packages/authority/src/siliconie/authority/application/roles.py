"""Roles: platform roles built from the packages' suggestions, and custom roles a container defines (D4)."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from siliconie.kernel import ConfigurationError, Context, ContainerRef, NotFound, new_id
from siliconie.kernel.audiences import audiences

from ..domain import rules
from ..domain.entities import CONTAINER_WIDE, EVERYONE_ROLE, EVERYTHING, Role
from ..domain.errors import Blocked, Rejected
from .catalogue import catalogue
from .events import RoleChanged
from .ports import at_platform, now, refusals, store

# Roles the framework shapes beyond their suggested permissions; written again on every sync. A super administrator
# runs the platform at the root and does not reach into places; staff who must act inside one hold a role that
# crosses boundaries (place_admin, support, or any a package suggests with ``crosses``) and open access to it.
SHAPES = {
    "owner": {"wildcard": CONTAINER_WIDE},
    "super_admin": {"wildcard": EVERYTHING, "crosses_boundaries": False},
    "place_admin": {"wildcard": CONTAINER_WIDE, "crosses_boundaries": True},
}


def _shape(code: str, combined: Any) -> dict[str, Any]:
    from siliconie.kernel.audiences import ROOT

    shape = dict(SHAPES.get(code, {}))
    shape.setdefault("crosses_boundaries", bool(combined.crosses))
    if shape["crosses_boundaries"]:
        aud = audiences.get(combined.audience)
        if aud is None or aud.scope != ROOT:
            raise ConfigurationError(f"the role {code!r} crosses boundaries, so it must be for a root audience")
    return shape


def sync() -> list[str]:
    """Write the platform roles the installed packages suggest. Their permissions follow the code; what platform
    admins added stays. A role no package suggests any more is retired. Answers the codes written."""
    s, at = store(), now()
    suggested: dict[str, Any] = {}
    for combined in audiences.roles():
        other = suggested.get(combined.name)
        if other is not None:
            raise ConfigurationError(f"the role {combined.name!r} is suggested for both the {other.audience!r} and "
                                     f"{combined.audience!r} audiences; give one of them another name")
        suggested[combined.name] = combined
    existing = {r.code: r for r in s.roles.platform()}
    for code, combined in suggested.items():
        role = existing.get(code)
        if role is None:
            role = Role(id=new_id(), code=code, label=combined.label, audience=combined.audience,
                        permissions=sorted(combined.permissions), suggested=True, created_at=at, updated_at=at,
                        **_shape(code, combined))
            s.roles.add(role)
            continue
        role.permissions, role.label, role.audience = sorted(combined.permissions), combined.label, combined.audience
        for key, value in _shape(code, combined).items():
            setattr(role, key, value)
        role.added_permissions = [p for p in role.added_permissions if p not in combined.permissions]
        role.suggested, role.retired, role.updated_at = True, False, at
        s.roles.save(role)
    for code, role in existing.items():
        if code not in suggested and role.suggested and not role.retired:
            role.retired, role.updated_at = True, at
            s.roles.save(role)
    return sorted(suggested)


def get(role_id: UUID) -> Role:
    found = store().roles.get(role_id)
    if found is None:
        raise NotFound(code="role_not_found")
    return found


def offered(where: ContainerRef) -> list[Role]:
    """The roles that can be assigned here: platform roles (those for root-scoped audiences only at the root),
    and the custom roles of this container and those above it."""
    from siliconie.kernel.audiences import ROOT

    out = []
    for r in store().roles.platform():
        if r.retired or r.code == EVERYONE_ROLE:
            continue
        aud = audiences.get(r.audience)
        if aud is not None and aud.scope == ROOT and not at_platform(where):
            continue
        out.append(r)
    for cid in where.path:
        out.extend(store().roles.of_container(cid))
    return out


def by_code(code: str, where: ContainerRef) -> Role:
    for r in offered(where):
        if r.code == code:
            return r
    raise NotFound(code="role_not_found")


def _check_custom(code: str, label: str, permissions: Iterable[str], audience: str) -> tuple[str, str, list[str]]:
    from siliconie.kernel.audiences import ROOT

    aud = audiences.get(audience)
    if aud is None or aud.scope == ROOT:
        raise Rejected("audience", "invalid")
    cat = catalogue()
    wanted = rules.check_permissions(permissions, set(cat.permissions))
    if any(p in cat.root_only for p in wanted):
        raise Rejected("permissions", "platform_only")
    return rules.check_code(code), rules.check_label(label), wanted


def create(ctx: Context, where: ContainerRef, *, code: str, label: str, permissions: Iterable[str],
           audience: str = "member") -> Role:
    from siliconie.kernel.settings import resolve

    from .assignments import check_within

    with refusals():
        if not resolve("authority.roles.custom", where):
            raise Blocked("custom_roles_off", "This container does not define its own roles.")
        code, label, wanted = _check_custom(code, label, permissions, audience)
        at = now()
        role = Role(id=new_id(), code=code, label=label, audience=audience, container_id=where.id,
                    permissions=wanted, created_at=at, updated_at=at)
        check_within(ctx, role, where)
        if any(r.code == code for r in offered(where)) or not store().roles.add(role):
            raise Blocked("code_taken", "A role with this code is already offered here.")
    ctx.changed("code", "label", "permissions", resource=role.id)
    ctx.emit(RoleChanged(role=role.id, code=role.code, container=where.id, change="created"))
    return role


def _custom_here(role_id: UUID, where: ContainerRef) -> Role:
    role = get(role_id)
    if role.container_id != where.id:
        raise NotFound(code="role_not_found")
    return role


def update(ctx: Context, where: ContainerRef, role_id: UUID, *, label: str | None = None,
           permissions: Iterable[str] | None = None) -> Role:
    from .assignments import check_within

    role = _custom_here(role_id, where)
    with refusals():
        if label is not None:
            role.label = rules.check_label(label)
        if permissions is not None:
            _, _, role.permissions = _check_custom(role.code, role.label, permissions, role.audience)
        check_within(ctx, role, where)
    role.updated_at = now()
    store().roles.save(role)
    ctx.changed("label", "permissions", resource=role.id)
    ctx.emit(RoleChanged(role=role.id, code=role.code, container=where.id, change="updated"))
    return role


def delete(ctx: Context, where: ContainerRef, role_id: UUID) -> None:
    role = _custom_here(role_id, where)
    if store().assignments.uses_role(role.id):
        with refusals():
            raise Blocked("role_in_use", "Revoke this role from everyone first.")
    store().roles.delete(role.id)
    ctx.changed("status", resource=role.id)
    ctx.emit(RoleChanged(role=role.id, code=role.code, container=where.id, change="deleted"))


def change_platform(ctx: Context, role_id: UUID, *, label: str | None = None, add: Iterable[str] = (),
                    remove: Iterable[str] = ()) -> Role:
    """Platform admins may add permissions to a platform role, and take back what they added; never what the
    packages suggest (D4)."""
    role = get(role_id)
    if not role.platform:
        raise NotFound(code="role_not_found")
    cat = catalogue()
    with refusals():
        if label is not None:
            role.label = rules.check_label(label)
        added = rules.check_permissions([*role.added_permissions, *add], set(cat.permissions))
        gone = set(remove)
        if gone & set(role.permissions):
            raise Rejected("remove", "suggested_permission")
        role.added_permissions = [p for p in added if p not in gone and p not in role.permissions]
    role.updated_at = now()
    store().roles.save(role)
    ctx.changed("label", "added_permissions", resource=role.id)
    ctx.emit(RoleChanged(role=role.id, code=role.code, container=None, change="updated"))
    return role

