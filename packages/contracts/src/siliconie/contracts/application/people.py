"""Who is on which side. Whoever belongs to the contractor does not value, certify or pay its work."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace
from uuid import UUID

from siliconie.kernel import ActorRef, Context, allowed
from siliconie.kernel.isolation import system_context

from siliconie.container.interface import api as containers
from siliconie.identity.interface import api as identity

from ..domain import entities as e
from ..domain.errors import Refused

READ, MANAGE, WORK = "contracts.read", "contracts.manage", "contracts.work"


def holds(ctx: Context, person: UUID, permission: str) -> bool:
    """Whether they hold the permission in ``ctx``'s place, not whether they used a second factor just now."""
    return allowed(replace(ctx, actor=ActorRef(person, "person", assurance=2)), permission)


def contractor_s(c: e.Contract) -> list[UUID]:
    """The contractor's people."""
    if c.place_id is not None:
        return containers.member_ids(c.place_id)
    return [c.person_id] if c.person_id is not None else []


def impartial(ctx: Context, c: e.Contract) -> None:
    mine = c.person_id == ctx.actor.id if c.place_id is None else containers.is_member(ctx.actor.id, c.place_id)
    if mine:
        raise Refused("contract_contractor_s_own")


def may_contract(ctx: Context, place: UUID | None, person: UUID | None) -> None:
    """A contractor that exists, and is not the place itself or one of its staff."""
    if place is not None:
        found = containers.container_of(place)
        if found is None or not found.active:
            raise Refused("no_such_place")
        if place == ctx.container.id:
            raise Refused("contract_with_itself")
    elif person is not None:
        if person not in identity.actors([person]):
            raise Refused("no_such_person")
        if holds(ctx, person, READ):
            raise Refused("contract_with_itself")


def staff(c: e.Contract) -> list[UUID]:
    """Who hears about a contract: whoever made it, or everybody who runs contracts when that person no longer
    does."""
    with system_context(c.container_id) as there:
        if c.created_by is not None and holds(there, c.created_by, MANAGE):
            return [c.created_by]
        return [p for p in containers.member_ids(c.container_id) if holds(there, p, MANAGE)]


def workers(c: e.Contract) -> list[UUID]:
    """Who hears about it at the contractor's: those who may act on it."""
    if c.place_id is None:
        return contractor_s(c)
    with system_context(c.place_id) as there:
        return [p for p in containers.member_ids(c.place_id) if holds(there, p, WORK)]


def names(ids: Iterable[UUID | None]) -> dict[UUID, str]:
    wanted = list(dict.fromkeys(p for p in ids if p is not None))
    found: dict[UUID, str] = {}
    for at in range(0, len(wanted), 500):
        found |= {k: a.display_name for k, a in identity.actors(wanted[at:at + 500]).items()}
    return found


def contractors(found: list[e.Contract]) -> dict[UUID, str]:
    """What each contract's contractor is called, by contract."""
    places = containers.names(c.place_id for c in found if c.place_id is not None)
    persons = names(c.person_id for c in found if c.place_id is None)
    return {c.id: (places.get(c.place_id, "") if c.place_id else persons.get(c.person_id, "")) for c in found}
