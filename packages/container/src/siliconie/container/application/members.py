"""Who belongs to a container: joining, leaving, and administrators letting people in or out."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, NotFound, new_id, on, types

from siliconie.identity.interface import api as identity

from ..domain import rules
from ..domain.entities import ACTIVE, ADDED, JOINED, SIGNED_UP, Container, Membership
from ..domain.errors import Blocked
from .containers import setting
from .events import MemberJoined, MemberLeft, MemberRemoved, MemberRestored, MemberSuspended
from .ports import check_promised, guard, now, refusals, store


def default_roles(container: Container) -> tuple[str, ...]:
    roles = setting("container.member.roles", container) or []
    return tuple(r for r in roles if isinstance(r, str))


def admit(ctx: Context, container: Container, member_id: UUID, *, origin: str, origin_id: str = "",
          roles: Iterable[str] = (), member_kind: str = "person", by_self: bool = False) -> Membership:
    """Make someone a member, or bring a former member back. ``by_self`` is for joining by oneself, which a
    removed member may not do."""
    s = store()
    with refusals():
        if not container.active:
            raise Blocked("container_not_active", "This container is not active.")
        existing = s.memberships.get(container.id, member_id)
        status = existing.status if existing else None
        (rules.check_join if by_self else rules.check_admitted)(status)
    at = now()
    if existing is None:
        existing = Membership(id=new_id(), container_id=container.id, member_id=member_id, member_kind=member_kind,
                              origin=origin, origin_id=origin_id, joined_at=at, changed_by=ctx.actor.id)
        s.memberships.add(existing)
    else:
        existing.status, existing.origin, existing.origin_id = ACTIVE, origin, origin_id
        existing.joined_at, existing.ended_at, existing.changed_by = at, None, ctx.actor.id
        s.memberships.save(existing)
    ctx.changed("membership", resource=existing.id)
    ctx.emit(MemberJoined(container=container.id, member=member_id, member_kind=member_kind, origin=origin,
                          roles=tuple(roles) or default_roles(container)))
    return existing


def join(ctx: Context, container: Container) -> Membership:
    """Join a public container."""
    with refusals():
        if not rules.joins_directly(container.visibility):
            raise Blocked("join_closed", "This container takes members by request or invitation only.")
    return admit(ctx, container, ctx.actor.id, origin=JOINED, by_self=True)


def add(ctx: Context, container: Container, person_id: UUID, roles: Iterable[str]) -> Membership:
    """An administrator adds a person directly."""
    found = identity.actor(person_id)
    if found is None or found.kind not in types.kinds("person") or not found.active:
        raise NotFound(code="person_not_found")
    with refusals():
        roles = rules.check_roles(roles)
    check_promised(ctx, container.id, roles)
    return admit(ctx, container, person_id, origin=ADDED, roles=roles)


_EVENTS = {"suspend": MemberSuspended, "restore": MemberRestored, "remove": MemberRemoved, "leave": MemberLeft}


def change(ctx: Context, container: Container, member_id: UUID, action: str) -> Membership:
    """Suspend, restore or remove a member, or leave. Administrators cannot change their own place in the
    container they are working in: that would cut off their own access."""
    s = store()
    found = s.memberships.get(container.id, member_id)
    if found is None:
        raise NotFound(code="member_not_found")
    with refusals():
        if action != "leave" and member_id == ctx.actor.id and container.id == ctx.container.id:
            raise Blocked("own_place", "You cannot change your own place in the container you are using.")
        to = rules.member_change(found.status, action)
    if action in ("suspend", "remove", "leave"):
        guard(ctx, container.id, member_id, action)
    found.status, found.changed_by = to, ctx.actor.id
    if to in ("left", "removed"):
        found.ended_at = now()
    s.memberships.save(found)
    ctx.changed("status", resource=found.id)
    ctx.emit(_EVENTS[action](container=container.id, member=member_id))
    return found


def leave(ctx: Context, container: Container) -> Membership:
    return change(ctx, container, ctx.actor.id, "leave")


# Listeners -----------------------------------------------------------------------------------------------------

@on("identity.person.registered")
def join_on_sign_up(ctx: Context, event: Any) -> None:
    """Someone signed up in this container: make them a member when the container says so."""
    container = store().containers.get(ctx.container.id)
    if container is None or not container.active or not setting("container.join_on_sign_up", container):
        return
    existing = store().memberships.get(container.id, event.person)
    if existing is None:
        admit(ctx, container, event.person, origin=SIGNED_UP)


@on("identity.account.closed")
def end_memberships(ctx: Context, event: Any) -> None:
    """An account closed: every membership ends, and open join requests are withdrawn."""
    at = now()
    store().memberships.end_all(event.person, at)
    store().requests.withdraw_all(event.person, at)


LISTENERS = [join_on_sign_up, end_memberships]

