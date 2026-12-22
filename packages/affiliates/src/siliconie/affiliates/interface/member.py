"""Affiliates for signed-in people (``member``): joining a place's program, their codes and earnings, and the
code a buyer came through."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Limit, command, query

from ..application import commissions, members, payouts, referrals
from ..application.ports import refusals, store
from . import shapes

TAKE_PART = "affiliates.take_part"
PERMISSIONS = [TAKE_PART]
JOIN_LIMIT = (Limit(10, 60, per="actor"), Limit(60, 3600, per="actor"))
ATTRIBUTE_LIMIT = (Limit(30, 60, per="actor"), Limit(300, 3600, per="actor"))


def _mine(a: Any) -> dict[str, Any]:
    from siliconie.container.interface import api as containers

    program = store().programs.of(a.container_id)
    return {**shapes.affiliate(a, staff=False),
            "place_name": containers.names([a.container_id]).get(a.container_id),
            "program": shapes.program(program),
            "referrals": store().referrals.count(a.id), "places": store().referrals.count(a.id, "place"),
            "totals": commissions.totals(a.id),
            "payouts": payouts.of(a.id)}


@dataclass
class Join:
    place: UUID | None = None  # empty: the place the call is made in, such as the platform for its own program
    payout_note: str = ""  # how you like to be paid, such as a mobile money number


@command("affiliates.join", permission=TAKE_PART, limits=JOIN_LIMIT)
def join(ctx: Context, data: Join) -> dict[str, Any]:
    """Join a place's affiliate program and get a code to share. Open programs take you at once; others ask the
    place first."""
    with refusals():
        return _mine(members.join(ctx, data.place or ctx.container.id, data.payout_note))


@dataclass
class ByPlace:
    place: UUID | None = None  # empty: the place the call is made in


@command("affiliates.leave", permission=TAKE_PART)
def leave(ctx: Context, data: ByPlace) -> dict[str, Any]:
    """Stop sharing your code at a place. What you earned is still paid."""
    with refusals():
        return _mine(members.leave(ctx, data.place or ctx.container.id))


@dataclass
class Note:
    place: UUID | None = None
    payout_note: str = ""


@command("affiliates.payout_note.set", permission=TAKE_PART)
def payout_note_set(ctx: Context, data: Note) -> dict[str, Any]:
    with refusals():
        return _mine(members.note(ctx, data.place or ctx.container.id, data.payout_note))


@dataclass
class Nothing:
    pass


@query("affiliates.mine", permission=TAKE_PART)
def mine(ctx: Context, data: Nothing) -> dict[str, Any]:
    """The programs you joined: your code, clicks, buyers referred, and what you earned, are owed and were paid."""
    return {"items": [_mine(a) for a in store().affiliates.of_person(ctx.actor.id)]}


@query("affiliates.earnings", permission=TAKE_PART)
def earnings(ctx: Context, data: ByPlace) -> dict[str, Any]:
    """Your commissions at one place, newest first, with the order numbers they came from."""
    with refusals():
        item = members.mine(ctx, data.place or ctx.container.id)
    rows = sorted(store().commissions.of_affiliate(item.id), key=lambda c: c.created_at or 0, reverse=True)
    return {"items": shapes.commissions(rows[:200], staff=False)}


@dataclass
class Code:
    code: str


@command("affiliates.referral.attribute", permission=TAKE_PART, limits=ATTRIBUTE_LIMIT)
def attribute(ctx: Context, data: Code) -> dict[str, Any]:
    """You came to a place through this code: your next orders there earn for it until the program's window ends.
    The latest code wins; your own code earns nothing."""
    return referrals.attribute(ctx, data.code)


OPERATIONS = [join, leave, payout_note_set, mine, earnings, attribute]
