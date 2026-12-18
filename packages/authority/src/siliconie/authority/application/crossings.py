"""Platform staff opening access to a place: with a reason, for a short time, told to the place's owners and kept
for them to see. Only while a window is open do staff roles that cross boundaries count inside that place."""
from __future__ import annotations

from datetime import timedelta
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, NotFound, new_id

from ..domain.entities import Crossing
from ..domain.errors import Blocked, Rejected
from .access import access
from .events import CrossingClosed, CrossingOpened
from .ports import at_platform, now, platform_root, ref, refusals, store

MOST_MINUTES = 240


def _crossing_roles(person: UUID) -> list[str]:
    platform = platform_root()
    if platform is None:
        return []
    held = store().assignments.held(person, [platform])
    roles = store().roles.many({a.role_id for a in held})
    at = now()
    return sorted({roles[a.role_id].code for a in held
                   if a.is_effective(at) and a.role_id in roles and roles[a.role_id].crosses_boundaries
                   and not roles[a.role_id].retired})


def open_(ctx: Context, container_id: UUID, reason: str, minutes: int) -> Crossing:
    reason = (reason or "").strip()
    with refusals():
        if len(reason) < 10:
            raise Rejected("reason", "reason_too_short")
        if not 1 <= int(minutes) <= MOST_MINUTES:
            raise Rejected("minutes", "crossing_too_long")
        where = ref(container_id)
        if at_platform(where) or where.boundary != where.id:
            raise Blocked("not_a_place", "Access is opened to a place: a container that is its own boundary.")
        if not ctx.actor.system and not _crossing_roles(ctx.actor.id):
            raise Blocked("no_crossing_role", "Only platform staff whose role reaches into places can open access.")
    at = now()
    found = Crossing(id=new_id(), person_id=ctx.actor.id, container_id=where.id, reason=reason[:500],
                     opened_at=at, until=at + timedelta(minutes=int(minutes)))
    store().crossings.add(found)
    ctx.changed("crossing", resource=found.id)
    ctx.emit(CrossingOpened(crossing=found.id, person=found.person_id, container=found.container_id,
                            reason=found.reason, until=found.until.isoformat()))
    return found


def close(ctx: Context, crossing_id: UUID, *, anyone: bool = False) -> Crossing:
    found = store().crossings.get(crossing_id)
    if found is None or (not anyone and found.person_id != ctx.actor.id):
        raise NotFound(code="crossing_not_found")
    if found.is_open(now()):
        found.closed_at, found.closed_by = now(), ctx.actor.id
        store().crossings.save(found)
        ctx.changed("closed_at", resource=found.id)
        ctx.emit(CrossingClosed(crossing=found.id, person=found.person_id, container=found.container_id))
    return found


def mine_here(ctx: Context) -> dict[str, Any]:
    """What a staff member has open into the request's place, for screens to say so."""
    found = access(ctx.actor.id, ctx.container, now())
    return {"crossing": bool(found.crossing.roles), "roles": list(found.crossing.roles)}
