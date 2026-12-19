"""Who may decide: the roles people hold, from authority, and the permission to decide at all."""
from __future__ import annotations

from collections.abc import Collection
from dataclasses import replace
from uuid import UUID

from siliconie.kernel import ActorRef, ContainerRef, Context, allowed

from siliconie.authority.interface import api as authority
from siliconie.container.interface import api as containers

from ..domain import entities as e
from ..domain import rules

DECIDE = "approvals.decide"


def reach(place: ContainerRef) -> tuple[UUID, ...]:
    """The places whose flows and people count here: from the edge of the organisation down to the place."""
    return place.path[place.path.index(place.boundary):]


def person(ctx: Context) -> UUID | None:
    return ctx.actor.id if ctx.actor.id is not None and ctx.actor.is_a("person") else None


def roles(ctx: Context, who: UUID) -> list[str]:
    return authority.roles_of(who, ctx.container.id)


def deciders(ctx: Context, step: e.Step, barred: Collection[UUID] = ()) -> list[UUID]:
    """Who could decide a step now: named, or holding a named role, and allowed to decide here."""
    members = dict.fromkeys(p for place in reach(ctx.container) for p in containers.member_ids(place))
    found = [p for p in dict.fromkeys([*step.people, *(members if step.roles else ())])
             if p not in barred and rules.named(step, p, roles(ctx, p) if step.roles else ())]
    # Whether they hold the permission, not whether they are signed in with a second factor at this moment.
    return [p for p in found if allowed(replace(ctx, actor=ActorRef(p, "person", assurance=2)), DECIDE)]


def short(ctx: Context, steps: list[e.Step], barred: Collection[UUID] = ()) -> list[int]:
    """The numbers of steps too few people could decide now, so a request would wait there for good."""
    return [n for n, s in enumerate(steps, start=1) if len(deciders(ctx, s, barred)) < s.needed]
