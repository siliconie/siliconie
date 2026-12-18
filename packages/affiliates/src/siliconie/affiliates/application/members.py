"""People in a program: joining, leaving, and the place deciding on them."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused
from .events import AffiliateJoined
from .ports import as_uuid, now, store


def join(ctx: Context, place: Any, payout_note: str = "") -> e.Affiliate:
    """Join a place's program. Open programs take people at once; others wait for the place. Joining again after
    leaving asks again, with the same code."""
    s = store()
    place_id = as_uuid(place)
    program = s.programs.of(place_id)
    rules.may_join(program)
    assert program is not None
    person = ctx.actor.id
    found = s.affiliates.find(place_id, person)
    status = e.APPROVED if program.open else e.PENDING
    if found is not None:
        if found.status == e.SUSPENDED:
            raise Refused("affiliate_suspended")
        if found.status == e.LEFT:
            found.status = status
            found.joined_at = now()
        if payout_note:
            found.payout_note = payout_note.strip()[:200]
        s.affiliates.save(found)
        return found
    code = rules.new_code()
    while s.affiliates.by_code(code) is not None:
        code = rules.new_code()
    item = e.Affiliate(id=new_id(), container_id=place_id, person=person, code=code, status=status,
                       payout_note=payout_note.strip()[:200], joined_at=now(),
                       decided_at=now() if status == e.APPROVED else None)
    s.affiliates.add(item)
    ctx.emit(AffiliateJoined(affiliate=item.id, container=place_id, person=person, status=status))
    return item


def mine(ctx: Context, place: Any) -> e.Affiliate:
    found = store().affiliates.find(as_uuid(place), ctx.actor.id)
    if found is None:
        raise Refused("no_such_affiliate")
    return found


def leave(ctx: Context, place: Any) -> e.Affiliate:
    """Stop sharing the code. What was earned is still paid."""
    item = mine(ctx, place)
    item.status = e.LEFT
    store().affiliates.save(item)
    return item


def note(ctx: Context, place: Any, payout_note: str) -> e.Affiliate:
    item = mine(ctx, place)
    item.payout_note = (payout_note or "").strip()[:200]
    store().affiliates.save(item)
    return item


def find(ctx: Context, affiliate_id: UUID) -> e.Affiliate:
    found = store().affiliates.get(affiliate_id)
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_affiliate")
    return found


def decide(ctx: Context, affiliate_id: UUID, status: str | None, percent: Any = None,
           clear_percent: bool = False) -> e.Affiliate:
    """Approve or suspend an affiliate, or give them their own rate."""
    item = find(ctx, affiliate_id)
    if status:
        rules.decide(item, status)
        item.decided_at = now()
    if clear_percent:
        item.percent = None
    elif percent not in (None, ""):
        item.percent = rules.percent(percent)
    store().affiliates.save(item)
    return item


def listed(ctx: Context, status: str, after: str | None, limit: int) -> list[e.Affiliate]:
    return store().affiliates.page(ctx.container.id, status, after, limit)
