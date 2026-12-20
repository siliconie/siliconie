"""Assignments: a role held by a person in a container (D5), handed out without escalation (D13), with at least
one owner kept (D9)."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, ContainerRef, NotFound, new_id
from siliconie.kernel.settings import resolve

from siliconie.container.interface import api as containers

from ..domain import rules
from ..domain.entities import ACTIVE, ENDED, EXPIRED, OWNER_ROLE, REVOKED, SUSPENDED, Assignment, Role
from ..domain.errors import Blocked
from .access import access
from .catalogue import catalogue
from .roles import offered
from .events import Expired, Granted, Restored, Revoked, Suspended
from .ports import changed, now, refusals, store


def get(assignment_id: UUID, where: ContainerRef | None = None) -> Assignment:
    found = store().assignments.get(assignment_id)
    if found is None or (where is not None and found.container_id != where.id):
        raise NotFound(code="assignment_not_found")
    return found


def check_within(ctx: Context, role: Role, where: ContainerRef) -> None:
    """Nobody hands out what they do not hold here (D13). The system actor holds everything."""
    if ctx.actor.system:
        return
    held = access(ctx.actor.id, where, ctx.now)
    perms = set(held.inside.permissions) | set(held.crossing.permissions)
    wildcard = max((held.inside.wildcard, held.crossing.wildcard), key=len)
    if not rules.within(role, perms, wildcard, set(catalogue().root_only)):
        raise Blocked("beyond_your_role", "You can only hand out what you hold yourself.")


def _max_duration(where: ContainerRef) -> timedelta | None:
    value = resolve("authority.assignment.max_duration", where)
    return timedelta(seconds=value) if value else None


def grant(ctx: Context, person_id: UUID, where: ContainerRef, role: Role, *, start: datetime | None = None,
          until: datetime | None = None, origin: str = "grant", reason: str = "") -> Assignment:
    s, at = store(), now()
    with refusals():
        if not ctx.actor.system:
            if person_id == ctx.actor.id:
                raise Blocked("own_assignment", "You cannot give yourself a role.")
            check_within(ctx, role, where)
            rules.check_window(start, until, at, _max_duration(where))
        elif until is not None:
            rules.check_window(start, until, at, None)
        if role.id not in {r.id for r in offered(where)}:
            raise Blocked("role_not_offered", "This role is not offered here.")
        if not containers.is_member(person_id, where.id):
            raise Blocked("not_member", "Only members of this container can hold its roles.")
    found = s.assignments.find(person_id, where.id, role.id)
    if found is not None:
        found.effective_from, found.effective_until = start, until
        found.status, found.changed_at, found.reason = ACTIVE, at, reason or found.reason
        s.assignments.save(found)
        ctx.changed("effective_from", "effective_until", "status", resource=found.id)
        return found
    a = Assignment(id=new_id(), person_id=person_id, container_id=where.id, role_id=role.id, effective_from=start,
                   effective_until=until, origin=origin, reason=reason[:500],
                   assigned_by=None if ctx.actor.system else ctx.actor.id, created_at=at, changed_at=at)
    s.assignments.add(a)
    ctx.changed("role", resource=a.id)
    ctx.emit(Granted(assignment=a.id, person=person_id, container=where.id, role=role.code, origin=origin))
    return a


def _owner_guard(a: Assignment, role: Role, at: datetime) -> None:
    if role.code != OWNER_ROLE or not role.platform:
        return
    others = store().assignments.of_role(role.id, a.container_id)
    if rules.is_last_owner(others, a.person_id, at):
        raise Blocked("last_owner", "A container keeps at least one owner. Make someone else owner first.")


_TO = {"revoke": REVOKED, "suspend": SUSPENDED, "restore": ACTIVE}
_EVENTS = {"revoke": Revoked, "suspend": Suspended, "restore": Restored}


def change(ctx: Context, a: Assignment, action: str, *, reason: str = "",
           where: ContainerRef | None = None) -> Assignment:
    """Revoke, suspend or restore. People may give up their own role, but not otherwise change their own."""
    role = store().roles.get(a.role_id)
    at = now()
    with refusals():
        if a.status in ENDED:
            raise Blocked("assignment_ended", "This assignment has ended.")
        if action == "restore" and a.status != SUSPENDED or action == "suspend" and a.status != ACTIVE:
            raise Blocked("invalid_change")
        if not ctx.actor.system and a.person_id == ctx.actor.id and action != "revoke":
            raise Blocked("own_assignment", "You cannot change your own role.")
        if role is not None and action in ("revoke", "suspend"):
            _owner_guard(a, role, at)
        if role is not None and not ctx.actor.system and where is not None and action == "restore":
            check_within(ctx, role, where)
    a.status, a.changed_at = _TO[action], at
    if action == "revoke":
        a.revoked_by = None if ctx.actor.system else ctx.actor.id
        a.reason = reason[:500] or a.reason
    store().assignments.save(a)
    ctx.changed("status", resource=a.id)
    ctx.emit(_EVENTS[action](assignment=a.id, person=a.person_id, container=a.container_id,
                             role=role.code if role else ""))
    return a


def expire_due(ctx: Context, limit: int = 1000) -> int:
    """Mark assignments whose window has closed, and say so (D5)."""
    at, s = now(), store()
    due = s.assignments.due(at, limit)
    roles = s.roles.many({a.role_id for a in due})
    for a in due:
        a.status, a.changed_at = EXPIRED, at
        s.assignments.save(a)
        role = roles.get(a.role_id)
        ctx.emit(Expired(assignment=a.id, person=a.person_id, container=a.container_id,
                         role=role.code if role else ""))
    return len(due)


# Following membership (D15) ----------------------------------------------------------------------------------------

def follow(ctx: Context, container_id: UUID, person_id: UUID, action: str) -> int:
    """A member was suspended, restored, removed or left: their assignments there follow. Ownership checks do
    not apply here: container asked authority (the member guard) before it let the member go."""
    changed()  # membership alone gives access, so kept answers are stale even when no assignment changes
    s, at = store(), now()
    count = 0
    for a in s.assignments.held(person_id, [container_id]):
        if action == "suspend" and a.status == ACTIVE:
            a.status = SUSPENDED
        elif action == "restore" and a.status == SUSPENDED:
            a.status = ACTIVE
        elif action == "end" and a.status not in ENDED:
            a.status, a.revoked_by = REVOKED, None
        else:
            continue
        a.changed_at = at
        s.assignments.save(a)
        count += 1
    return count


def end_all(person_id: UUID) -> None:
    s, at = store(), now()
    for a in s.assignments.of_person(person_id):
        if a.status not in ENDED:
            a.status, a.changed_at = REVOKED, at
            s.assignments.save(a)


def guard_member(ctx: Any, container_id: UUID, member_id: UUID) -> None:
    """Before a member leaves, is removed or suspended: refuse when they are the last owner (D9)."""
    at = now()
    for a in store().assignments.held(member_id, [container_id]):
        role = store().roles.get(a.role_id)
        if role is not None and a.is_effective(at):
            with refusals():
                _owner_guard(a, role, at)



def hand_over(ctx: Context, where: ContainerRef, person_id: UUID, *, stay: bool = False) -> Assignment:
    """An owner makes another member an owner here and, unless ``stay``, stops being one: the two happen together,
    so the container is never left without an owner."""
    from .roles import by_code

    role = by_code(OWNER_ROLE, where)
    mine = store().assignments.find(ctx.actor.id, where.id, role.id)
    with refusals():
        if mine is None or not mine.is_effective(now()):
            raise Blocked("not_owner", "Only an owner of this place can hand it over.")
    given = grant(ctx, person_id, where, role, origin="hand_over")
    if not stay:
        change(ctx, mine, "revoke", reason="handed over", where=where)
        _keep_member_roles(ctx, where)
    return given


def _keep_member_roles(ctx: Context, where: ContainerRef) -> None:
    """A former owner with no role left keeps what every new member gets here, so they can still use the place."""
    import dataclasses

    from siliconie.kernel import SYSTEM

    from .roles import by_code

    at = now()
    if any(a.is_effective(at) for a in store().assignments.held(ctx.actor.id, {where.id})):
        return
    system = dataclasses.replace(ctx, actor=SYSTEM)
    for code in resolve("container.member.roles", where) or []:
        try:
            grant(system, ctx.actor.id, where, by_code(code, where), origin="hand_over")
        except NotFound:
            continue
