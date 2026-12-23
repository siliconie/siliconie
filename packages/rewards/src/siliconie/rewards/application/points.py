"""Kinds of points, changing balances, rewards and redemptions."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Changed, Given
from .ports import as_uuid, now, store


# -- kinds ----------------------------------------------------------------------------------------------------------
def kind(place: UUID, key: Any) -> e.Points:
    s = store().points
    found = None
    if isinstance(key, str) and rules.CODE.match(key.strip().lower()):
        found = s.by_code(place, key.strip().lower())
    if found is None:
        try:
            found = s.get(as_uuid(key, "no_such_points"))
        except Refused:
            found = None
    if found is None or found.container_id != place:
        raise Refused("no_such_points")
    return found


def _shape_kind(p: e.Points, given: dict[str, Any]) -> e.Points:
    if "name" in given:
        p.name = rules.name(given["name"])
    if given.get("transferable") is not None:
        p.transferable = bool(given["transferable"])
    if "most" in given:
        p.most = rules.maybe(given["most"], "most")
    if given.get("active") is not None:
        p.active = bool(given["active"])
    return p


def create_kind(ctx: Context, given: dict[str, Any]) -> e.Points:
    code = rules.code(given.get("code"))
    if store().points.by_code(ctx.container.id, code):
        raise Refused("points_code_taken")
    p = _shape_kind(e.Points(id=new_id(), container_id=ctx.container.id, code=code, name="", created_at=now()),
                    {"name": given.get("name"), **{k: v for k, v in given.items() if k != "code"}})
    store().points.add(p)
    ctx.changed("rewards.points", resource=p.id)
    return p


def change_kind(ctx: Context, key: Any, given: dict[str, Any]) -> e.Points:
    p = _shape_kind(kind(ctx.container.id, key), given)
    store().points.save(p)
    ctx.changed("rewards.points", resource=p.id)
    return p


# -- balances -------------------------------------------------------------------------------------------------------
def move(ctx: Context, p: e.Points, person: UUID, kind_: str, amount: int, *, reason: str = "", key: str = "",
         other: UUID | None = None, redemption: UUID | None = None) -> e.Entry:
    """Add (amount above nothing) or take points, never leaving less than nothing or more than the most."""
    s = store()
    held = s.balances.locked(p.id, person, p.container_id)
    after = held + amount
    if after < 0:
        raise Refused("not_enough_points")
    if amount > 0 and p.most is not None and after > p.most:
        raise Refused("points_over_most")
    s.balances.set(p.id, person, after)
    entry = e.Entry(id=new_id(), container_id=p.container_id, points_id=p.id, person_id=person, kind=kind_,
                    amount=amount, balance=after, reason=reason[:300], key=key[:120], by=ctx.actor.id if ctx.actor
                    else None, other_id=other, redemption_id=redemption, at=now())
    s.entries.add(entry)
    ctx.emit(Changed(entry=entry.id, container=p.container_id, person=person, kind=kind_, amount=amount))
    ctx.changed("rewards.balance", resource=person)
    return entry


def award(ctx: Context, place: UUID, person: UUID, points: Any, amount: Any, reason: str = "",
          key: str = "") -> e.Entry:
    p = kind(place, points)
    if not p.active:
        raise Refused("points_retired")
    n = rules.count(amount, "amount")
    if key:
        done = store().entries.by_key(p.id, key)
        if done is not None:
            return done
    return move(ctx, p, person, e.AWARDED, n, reason=reason, key=key)


def take(ctx: Context, place: UUID, person: UUID, points: Any, amount: Any, reason: str) -> e.Entry:
    if not str(reason or "").strip():
        raise Rejected("reason", "required")
    return move(ctx, kind(place, points), person, e.TAKEN, -rules.count(amount, "amount"), reason=reason)


def send(ctx: Context, points: Any, to: UUID, amount: Any, note: str = "") -> e.Entry:
    p = kind(ctx.container.id, points)
    if not p.transferable or not p.active:
        raise Refused("points_not_transferable")
    if to == ctx.actor.id:
        raise Rejected("to", "send_to_yourself")
    n = rules.count(amount, "amount")
    first, second = sorted([ctx.actor.id, to], key=str)  # always lock in the same order
    store().balances.locked(p.id, first, p.container_id)
    store().balances.locked(p.id, second, p.container_id)
    out = move(ctx, p, ctx.actor.id, e.SENT, -n, reason=note, other=to)
    move(ctx, p, to, e.RECEIVED, n, reason=note, other=ctx.actor.id)
    return out


# -- rewards --------------------------------------------------------------------------------------------------------
def offer(place: UUID, key: Any, *, lock: bool = False) -> e.Offer:
    k = as_uuid(key, "no_such_reward")
    found = store().offers.locked(k) if lock else store().offers.get(k)
    if found is None or found.container_id != place:
        raise Refused("no_such_reward")
    return found


def _shape_offer(o: e.Offer, given: dict[str, Any]) -> e.Offer:
    if "name" in given:
        o.name = rules.name(given["name"])
    if given.get("price") is not None:
        o.price = rules.count(given["price"], "price")
    if "description" in given:
        o.description = str(given["description"] or "")[:2000]
    for f in ("stock", "per_person"):
        if f in given:
            setattr(o, f, rules.maybe(given[f], f))
    for f in ("starts_at", "ends_at"):
        if f in given:
            setattr(o, f, given[f])
    if given.get("active") is not None:
        o.active = bool(given["active"])
    if o.starts_at and o.ends_at and o.ends_at <= o.starts_at:
        raise Rejected("ends_at", "reward_ends_before_start")
    return o


def create_offer(ctx: Context, given: dict[str, Any]) -> e.Offer:
    p = kind(ctx.container.id, given.get("points"))
    o = _shape_offer(e.Offer(id=new_id(), container_id=ctx.container.id, points_id=p.id, name="", price=0,
                             created_at=now()), {k: v for k, v in given.items() if k != "points"})
    if not o.name or not o.price:
        raise Rejected("price" if o.name else "name", "required")
    store().offers.add(o)
    ctx.changed("rewards.offer", resource=o.id)
    return o


def change_offer(ctx: Context, key: Any, given: dict[str, Any]) -> e.Offer:
    o = _shape_offer(offer(ctx.container.id, key), given)
    store().offers.save(o)
    ctx.changed("rewards.offer", resource=o.id)
    return o


def redeem(ctx: Context, key: Any) -> e.Redemption:
    o = offer(ctx.container.id, key, lock=True)
    if not o.open(now()):
        raise Refused("reward_not_open")
    me = ctx.actor.id
    if o.per_person is not None and store().redemptions.taken(o.id, me) >= o.per_person:
        raise Refused("reward_limit_reached")
    p = kind(ctx.container.id, o.points_id)
    r = e.Redemption(id=new_id(), container_id=o.container_id, offer_id=o.id, points_id=p.id, person_id=me,
                     price=o.price, created_at=now())
    move(ctx, p, me, e.SPENT, -o.price, reason=o.name, redemption=r.id)
    store().redemptions.add(r)
    if o.stock is not None:
        o.stock -= 1
        store().offers.save(o)
    ctx.changed("rewards.redemption", resource=r.id)
    return r


def redemption(place: UUID, key: Any) -> e.Redemption:
    found = store().redemptions.locked(as_uuid(key, "no_such_redemption"))
    if found is None or found.container_id != place:
        raise Refused("no_such_redemption")
    return found


def give(ctx: Context, key: Any) -> e.Redemption:
    r = redemption(ctx.container.id, key)
    if r.status != e.ISSUED:
        raise Refused(f"redemption_{r.status}")
    r.status, r.given_at, r.given_by = e.GIVEN, now(), ctx.actor.id
    store().redemptions.save(r)
    ctx.emit(Given(redemption=r.id, container=r.container_id, person=r.person_id))
    ctx.changed("rewards.redemption", resource=r.id)
    return r


def cancel(ctx: Context, key: Any, *, own: bool = False) -> e.Redemption:
    """Give the points back and the reward to the stock."""
    r = redemption(ctx.container.id, key)
    if own and r.person_id != ctx.actor.id:
        raise Refused("no_such_redemption")
    if r.status != e.ISSUED:
        raise Refused(f"redemption_{r.status}")
    r.status = e.CANCELLED
    store().redemptions.save(r)
    p = kind(ctx.container.id, r.points_id)
    move(ctx, p, r.person_id, e.REFUNDED, r.price, reason="", redemption=r.id)
    o = store().offers.locked(r.offer_id)
    if o is not None and o.stock is not None:
        o.stock += 1
        store().offers.save(o)
    ctx.changed("rewards.redemption", resource=r.id)
    return r
