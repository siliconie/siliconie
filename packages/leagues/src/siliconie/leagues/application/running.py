"""Running a league: setting it up, opening it, the standings, settling it with places and prizes, calling it
off."""
from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id
from siliconie.kernel.isolation import system_context

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Cancelled, Placed
from .ports import as_uuid, checkout, games, now, store


def league(ctx: Context, key: UUID, *, lock: bool = False) -> e.League:
    lg = store().leagues.locked(key) if lock else store().leagues.get(key)
    if lg is None or lg.container_id != ctx.container.id:
        raise Refused("no_such_league")
    return lg


def _when(value: Any, name: str) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        out = value
    else:
        try:
            out = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            raise Rejected(name, "invalid") from None
    if out.tzinfo is None:
        raise Rejected(name, "needs_time_zone")
    return out


def set_league(ctx: Context, key: UUID | None, given: dict[str, Any]) -> e.League:
    lg = (e.League(id=new_id(), container_id=ctx.container.id, title="", created_by=ctx.actor.id,
                   created_at=now()) if key is None else league(ctx, key, lock=True))
    if lg.status in (e.SETTLED, e.CANCELLED):
        raise Refused("league_is_over")
    entered = key is not None and store().entries.taken(lg.id) > 0
    if key is None or "title" in given:
        lg.title = rules.text(given.get("title"), "title", 120, needed=True)
    if "summary" in given:
        lg.summary = rules.text(given["summary"], "summary", 2000)
    for name in ("kind", "game", "fee", "currency"):
        if name in given and entered:
            raise Refused("league_has_entries")
    if "kind" in given:
        if given["kind"] not in e.KINDS:
            raise Rejected("kind", "invalid_league_kind")
        lg.kind = given["kind"]
    if "game" in given:
        gid = as_uuid(given["game"], "game")
        if gid is not None:
            link = games()
            if link is None:
                raise Rejected("game", "games_not_installed")
            g = link.game(gid)
            if g is None or g["container"] != ctx.container.id:
                raise Rejected("game", "no_such_game_here")
        lg.game_id = gid
    if "starts_at" in given:
        lg.starts_at = _when(given["starts_at"], "starts_at")
    if "ends_at" in given:
        lg.ends_at = _when(given["ends_at"], "ends_at")
    if lg.starts_at and lg.ends_at and lg.ends_at <= lg.starts_at:
        raise Rejected("ends_at", "ends_before_it_starts")
    if "max_entrants" in given:
        lg.max_entrants = rules.number(given["max_entrants"], "max_entrants", 0, 100000)
    if "fee" in given:
        lg.fee = rules.money(given["fee"], "fee")
    if "currency" in given:
        lg.currency = rules.text(given["currency"], "currency", 3, needed=True).upper()
    if "prizes" in given:
        lg.prizes = rules.prizes(given["prizes"], e.MAX_PRIZES)
    if "win_points" in given:
        lg.win_points = rules.number(given["win_points"], "win_points", 0, 100)
    if "draw_points" in given:
        lg.draw_points = rules.number(given["draw_points"], "draw_points", 0, 100)
    if key is None:
        store().leagues.add(lg)
    else:
        store().leagues.save(lg)
    ctx.changed("leagues.league", resource=lg.id)
    return lg


def open_league(ctx: Context, key: UUID) -> e.League:
    lg = league(ctx, key, lock=True)
    if lg.status != e.DRAFT:
        raise Refused("league_not_a_draft")
    if lg.starts_at is None or lg.ends_at is None:
        raise Refused("league_needs_dates")
    if lg.kind == e.GAME and lg.game_id is None:
        raise Refused("league_needs_a_game")
    if lg.fee > 0 and checkout() is None:
        raise Refused("paid_entry_unavailable")
    lg.status = e.OPEN
    store().leagues.save(lg)
    ctx.changed("leagues.league", resource=lg.id)
    return lg


def standings(lg: e.League) -> list[dict[str, Any]]:
    entries = store().entries.of(lg.id, (e.CONFIRMED,))
    if lg.kind == e.MATCHES:
        return rules.table(entries, store().matches.of(lg.id), lg.win_points, lg.draw_points)
    link = games()
    rows = []
    for x in entries:
        best = link.best(lg.game_id, x.person_id, lg.starts_at, lg.ends_at) if link and lg.game_id else None
        score, correct, seconds = (best["score"], best["correct"], best["seconds"]) if best else (0, 0, 0)
        rows.append({"entry": x.id, "name": x.name, "person": x.person_id, "score": score, "correct": correct,
                     "seconds": seconds, "played": best is not None,
                     "key": (not best, -score, -correct, seconds)})
    rows.sort(key=lambda r: (r["key"], r["name"].lower()))
    return rules.placed(rows)


def settle(ctx: Context, key: UUID) -> e.League:
    """Fix the places once the league has ended, and give the prizes."""
    lg = league(ctx, key, lock=True)
    if lg.status != e.OPEN:
        raise Refused("league_not_open")
    if lg.ends_at is None or now() < lg.ends_at:
        raise Refused("league_not_ended")
    prizes = {p["place"]: p for p in lg.prizes}
    for row in standings(lg):
        x = store().entries.locked(row["entry"])
        p = prizes.get(row["place"])
        x.place, x.prize = row["place"], p["title"] if p else ""
        store().entries.save(x)
        ctx.emit(Placed(league=lg.id, container=lg.container_id, person=x.person_id, title=lg.title,
                        place=row["place"], prize=x.prize, xp=p["xp"] if p else 0))
    lg.status, lg.settled_at = e.SETTLED, now()
    store().leagues.save(lg)
    ctx.changed("leagues.league", resource=lg.id)
    return lg


def cancel(ctx: Context, key: UUID) -> e.League:
    """Call a league off: entries end, paid ones are refunded where payments can, and entrants are told."""
    lg = league(ctx, key, lock=True)
    if lg.status in (e.SETTLED, e.CANCELLED):
        raise Refused("league_is_over")
    for x in store().entries.of(lg.id, (e.PENDING, e.CONFIRMED)):
        was = x.status
        x = store().entries.locked(x.id)
        x.status = e.WITHDRAWN
        x.note = "league cancelled"
        if was == e.CONFIRMED and x.amount > 0 and x.payment_id is not None:
            how = checkout()
            with system_context(x.container_id) as there:
                if how is not None and how.refund(there, x.payment_id):
                    x.note += " (refunded)"
        store().entries.save(x)
        if was == e.CONFIRMED:
            ctx.emit(Cancelled(league=lg.id, container=lg.container_id, person=x.person_id, title=lg.title))
    lg.status = e.CANCELLED
    store().leagues.save(lg)
    ctx.changed("leagues.league", resource=lg.id)
    return lg


def remove(ctx: Context, key: UUID) -> None:
    lg = league(ctx, key)
    if store().entries.taken(lg.id) or store().entries.of(lg.id, (e.WITHDRAWN,)):
        raise Refused("league_has_entries")
    for mt in store().matches.of(lg.id):
        store().matches.remove(mt.id)
    store().leagues.remove(lg.id)
    ctx.changed("leagues.league", resource=lg.id)
