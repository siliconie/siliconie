"""Buyers coming through a code: counted when the link is opened, kept for the buyer once they are signed in."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from .ports import now, store


def _live(code: str) -> tuple[e.Affiliate, e.Program] | None:
    try:
        found = store().affiliates.by_code(rules.code(code))
    except Exception:
        return None
    if found is None or found.status != e.APPROVED:
        return None
    program = store().programs.of(found.container_id)
    if program is None or not program.active:
        return None
    return found, program


def click(code: str) -> dict[str, Any]:
    """Count an opened link. Answers the place the code is for, so the app can show it."""
    live = _live(code)
    if live is None:
        return {"valid": False, "place": None}
    store().affiliates.clicked(live[0].id)
    return {"valid": True, "place": live[0].container_id}


def attribute(ctx: Context, code: str) -> dict[str, Any]:
    """The signed-in buyer came through this code: their next orders at that place earn for it until the
    program's window ends. The latest code wins; a person's own code earns nothing."""
    live = _live(code)
    if live is None:
        return {"attributed": False, "place": None}
    affiliate, program = live
    if affiliate.person == ctx.actor.id:
        return {"attributed": False, "place": affiliate.container_id}
    at = now()
    store().referrals.put(e.Referral(id=new_id(), container_id=affiliate.container_id, buyer=ctx.actor.id,
                                     affiliate_id=affiliate.id, at=at,
                                     expires_at=rules.referral_until(program, at)))
    return {"attributed": True, "place": affiliate.container_id}
