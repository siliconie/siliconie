"""Who is on which side. Nobody is on both."""
from __future__ import annotations

from dataclasses import replace
from uuid import UUID

from siliconie.kernel import ActorRef, Context, allowed
from siliconie.kernel.isolation import system_context

from siliconie.container.interface import api as containers

from ..domain import entities as e
from ..domain.errors import Refused

READ, MANAGE, BID = "tender.read", "tender.manage", "tender.bid"


def holds(ctx: Context, person: UUID, permission: str) -> bool:
    """Whether they hold the permission in ``ctx``'s place, not whether they used a second factor just now."""
    return allowed(replace(ctx, actor=ActorRef(person, "person", assurance=2)), permission)


def may_bid(ctx: Context, tender: e.Tender, place: UUID | None) -> None:
    """The buyer's own staff cannot bid, nor a place in the same organisation."""
    with system_context(tender.container_id) as there:
        if holds(there, ctx.actor.id, READ):
            raise Refused("tender_own")
        if place is not None and (place in there.container.path or tender.container_id in ctx.container.path):
            raise Refused("tender_own")


def sides_with(person: UUID, bids: list[e.Bid]) -> bool:
    """Whether a person bids, or belongs to a place that does."""
    return any(b.person_id == person or (b.place_id is not None and containers.is_member(person, b.place_id))
               for b in bids)


def impartial(ctx: Context, bids: list[e.Bid]) -> None:
    if sides_with(ctx.actor.id, bids):
        raise Refused("tender_bidder_s_own")


def staff(ctx: Context, tender: e.Tender) -> list[UUID]:
    """Who hears about a tender at the buyer's: whoever made it, or everybody who runs tenders when that person no
    longer does. ``ctx`` is in the buyer's place."""
    if tender.created_by is not None and holds(ctx, tender.created_by, MANAGE):
        return [tender.created_by]
    return [p for p in containers.member_ids(tender.container_id) if holds(ctx, p, MANAGE)]
