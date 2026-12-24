"""How leagues are shown in answers."""
from __future__ import annotations

from typing import Any

from ..application import running
from ..application.ports import store
from ..domain import entities as e


def league(lg: e.League) -> dict[str, Any]:
    return {"id": lg.id, "title": lg.title, "summary": lg.summary, "kind": lg.kind, "game": lg.game_id,
            "starts_at": lg.starts_at, "ends_at": lg.ends_at, "max_entrants": lg.max_entrants, "fee": lg.fee,
            "currency": lg.currency, "prizes": lg.prizes, "win_points": lg.win_points,
            "draw_points": lg.draw_points, "status": lg.status, "entrants": store().entries.taken(lg.id),
            "settled_at": lg.settled_at}


def entry(x: e.Entry, *, staff: bool = False) -> dict[str, Any]:
    out = {"id": x.id, "league": x.league_id, "person": x.person_id, "name": x.name, "status": x.status,
           "amount": x.amount, "joined_at": x.joined_at, "place": x.place, "prize": x.prize}
    if staff:
        out.update({"payment": x.payment_id, "note": x.note})
    return out


def match(mt: e.Match, names: dict[Any, str]) -> dict[str, Any]:
    return {"id": mt.id, "round": mt.round, "at": mt.at, "home": mt.home_id, "home_name": names.get(mt.home_id, ""),
            "away": mt.away_id, "away_name": names.get(mt.away_id, ""), "home_score": mt.home_score,
            "away_score": mt.away_score, "status": mt.status}


def matches(lg: e.League) -> list[dict[str, Any]]:
    names = {x.id: x.name for x in store().entries.of(lg.id)}
    return [match(mt, names) for mt in store().matches.of(lg.id)]


def full(lg: e.League, *, staff: bool = False, me: Any = None) -> dict[str, Any]:
    out = {**league(lg), "standings": running.standings(lg)}
    if lg.kind == e.MATCHES:
        out["matches"] = matches(lg)
    if staff:
        out["entries"] = [entry(x, staff=True) for x in store().entries.of(lg.id)]
    if me is not None:
        mine = store().entries.find(lg.id, me)
        out["mine"] = entry(mine) if mine and mine.status != e.WITHDRAWN else None
    return out
