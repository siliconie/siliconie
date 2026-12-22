"""A place's kinds of leave, its holidays, and people's balances."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .ports import as_uuid, store


def kind(ctx: Context, kind_id: Any, *, usable: bool = False) -> e.Kind:
    found = store().kinds.get(as_uuid(kind_id, "kind") or new_id())
    if found is None or found.container_id != ctx.container.id:
        raise Rejected("kind", "no_such_kind")
    if usable and found.archived:
        raise Rejected("kind", "kind_archived")
    return found


def _apply(k: e.Kind, given: dict[str, Any]) -> None:
    if "name" in given:
        k.name = rules.text(given["name"], "name", 60, needed=True)
    if "paid" in given:
        k.paid = bool(given["paid"])
    if "days_a_year" in given:
        k.days_a_year = rules.days(given["days_a_year"], "days_a_year")
    if "carry_most" in given:
        k.carry_most = rules.days(given["carry_most"], "carry_most")
    if "notice_days" in given:
        n = given["notice_days"]
        if isinstance(n, bool) or not isinstance(n, int) or not 0 <= n <= 365:
            raise Rejected("notice_days", "out_of_range")
        k.notice_days = n
    for flag in ("may_go_below", "half_days", "archived"):
        if flag in given:
            setattr(k, flag, bool(given[flag]))


def create_kind(ctx: Context, given: dict[str, Any]) -> e.Kind:
    k = e.Kind(id=new_id(), container_id=ctx.container.id, name="")
    _apply(k, {"name": "", **given})
    if store().kinds.named(ctx.container.id, k.name):
        raise Rejected("name", "kind_exists")
    store().kinds.add(k)
    return k


def change_kind(ctx: Context, kind_id: Any, given: dict[str, Any]) -> e.Kind:
    k = kind(ctx, kind_id)
    _apply(k, given)
    other = store().kinds.named(ctx.container.id, k.name)
    if other is not None and other.id != k.id:
        raise Rejected("name", "kind_exists")
    store().kinds.save(k)
    return k


# -- holidays -------------------------------------------------------------------------------------------------------
def add_holiday(ctx: Context, day: Any, name: Any) -> e.Holiday:
    on = rules.day(day, "day")
    if on is None:
        raise Rejected("day", "required")
    if store().holidays.on(ctx.container.id, on):
        raise Rejected("day", "holiday_exists")
    h = e.Holiday(id=new_id(), container_id=ctx.container.id, day=on, name=rules.text(name, "name", 80, needed=True))
    store().holidays.add(h)
    return h


def remove_holiday(ctx: Context, holiday_id: Any) -> None:
    found = store().holidays.get(as_uuid(holiday_id, "id") or new_id())
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_holiday")
    store().holidays.remove(found.id)


def holidays(place: UUID, start: date, end: date) -> set[date]:
    return {h.day for h in store().holidays.between(place, start, end)}


# -- balances -------------------------------------------------------------------------------------------------------
def balance(place: UUID, person: UUID, k: e.Kind, year: int, *, lock: bool = False) -> e.Balance:
    """A person's balance of a kind in a year, made with the kind's allowance the first time it is needed."""
    found = store().balances.find(place, person, k.id, year, lock=lock)
    if found is None:
        found = e.Balance(id=new_id(), container_id=place, person_id=person, kind_id=k.id, year=year,
                          allowance=k.days_a_year)
        store().balances.add(found)
        if lock:
            found = store().balances.find(place, person, k.id, year, lock=True)
    return found


def standing(place: UUID, person: UUID, k: e.Kind, year: int, *, lock: bool = False) -> dict[str, Any]:
    b = balance(place, person, k, year, lock=lock)
    taken, waiting = store().requests.used(place, person, k.id, year)
    return {"balance": b, "taken": taken, "waiting": waiting, "available": rules.available(b, taken, waiting)}


def set_balance(ctx: Context, person: Any, kind_id: Any, year: int, given: dict[str, Any]) -> e.Balance:
    who = as_uuid(person, "person")
    if who is None:
        raise Rejected("person", "required")
    k = kind(ctx, kind_id)
    b = balance(ctx.container.id, who, k, year, lock=True)
    if "allowance" in given:
        b.allowance = rules.days(given["allowance"], "allowance")
    if "adjustment" in given:
        b.adjustment = rules.days(given["adjustment"], "adjustment", below=True)
    if "carried" in given:
        b.carried = rules.days(given["carried"], "carried")
    if "note" in given:
        b.note = rules.text(given["note"], "note", 500)
    store().balances.save(b)
    return b


def close_year(ctx: Context, year: int) -> int:
    """Carry what each person has left of each kind, up to the kind's most, into the next year. Run again, it
    sets the same."""
    kinds = {k.id: k for k in store().kinds.of(ctx.container.id)}
    done = 0
    for b in store().balances.of_year(ctx.container.id, year):
        k = kinds.get(b.kind_id)
        if k is None:
            continue
        taken, waiting = store().requests.used(ctx.container.id, b.person_id, k.id, year)
        nxt = balance(ctx.container.id, b.person_id, k, year + 1, lock=True)
        nxt.carried = rules.carry(k, rules.available(b, taken, Decimal(0)))
        store().balances.save(nxt)
        done += 1
    return done
