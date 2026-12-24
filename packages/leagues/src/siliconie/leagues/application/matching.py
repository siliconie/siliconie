"""Matches, in a match league: staff schedule them and record the scores."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .ports import as_uuid, store
from .running import _when, league


def set_match(ctx: Context, key: UUID | None, given: dict[str, Any]) -> e.Match:
    if key is None:
        lg = league(ctx, as_uuid(given.get("league"), "league") or UUID(int=0))
        mt = e.Match(id=new_id(), league_id=lg.id, container_id=lg.container_id, home_id=UUID(int=0),
                     away_id=UUID(int=0))
    else:
        mt = store().matches.get(key)
        if mt is None or mt.container_id != ctx.container.id:
            raise Refused("no_such_match")
        lg = league(ctx, mt.league_id)
    if lg.kind != e.MATCHES:
        raise Refused("not_a_match_league")
    if lg.status in (e.SETTLED, e.CANCELLED):
        raise Refused("league_is_over")
    for side in ("home", "away"):
        if key is None or side in given:
            x = store().entries.get(as_uuid(given.get(side), side) or UUID(int=0))
            if x is None or x.league_id != lg.id or x.status != e.CONFIRMED:
                raise Rejected(side, "no_such_entrant")
            setattr(mt, f"{side}_id", x.id)
    if mt.home_id == mt.away_id:
        raise Rejected("away", "same_entrant_twice")
    if "round" in given:
        mt.round = rules.number(given["round"], "round", 1, 1000)
    if "at" in given:
        mt.at = _when(given["at"], "at")
    if "home_score" in given or "away_score" in given:
        h, a = given.get("home_score", mt.home_score), given.get("away_score", mt.away_score)
        if h is None or a is None:
            mt.home_score = mt.away_score = None
            mt.status = e.SCHEDULED
        else:
            mt.home_score = rules.number(h, "home_score", 0, 10000)
            mt.away_score = rules.number(a, "away_score", 0, 10000)
            mt.status = e.PLAYED
    if given.get("cancelled"):
        mt.status, mt.home_score, mt.away_score = e.CALLED_OFF, None, None
    (store().matches.add if key is None else store().matches.save)(mt)
    ctx.changed("leagues.league", resource=lg.id)
    return mt


def remove(ctx: Context, key: UUID) -> None:
    mt = store().matches.get(key)
    if mt is None or mt.container_id != ctx.container.id:
        raise Refused("no_such_match")
    lg = league(ctx, mt.league_id)
    if lg.status in (e.SETTLED, e.CANCELLED):
        raise Refused("league_is_over")
    store().matches.remove(mt.id)
    ctx.changed("leagues.league", resource=lg.id)
