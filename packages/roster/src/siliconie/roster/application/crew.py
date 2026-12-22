"""A place's crew and their shifts. Writes take the place and the fields, so other packages (such as logistics for
its drivers) keep their people here as well as staff do through roster's own operations."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from siliconie.actor.interface import api as actors
from siliconie.container.interface import api as containers
from siliconie.kernel import Conflict, NotFound, new_id

from ..domain import entities as e
from ..domain import rules
from .ports import as_uuid, now, refusals, store


def get(crew_id: Any, place: UUID | None = None) -> e.Crew:
    try:
        found = store().crews.get(as_uuid(crew_id))
    except ValueError:
        found = None
    if found is None or (place is not None and found.container_id != place):
        raise NotFound(code="crew_not_found")
    return found


def _apply(c: e.Crew, given: dict[str, Any]) -> None:
    with refusals():
        if "name" in given:
            c.name = rules.text(given["name"], "name", 120, required=True)
        if "phone" in given:
            c.phone = rules.text(given["phone"], "phone", 30)
        if "skills" in given:
            c.skills = rules.skills(given["skills"])
    if "active" in given:
        c.active = bool(given["active"])


def add(place: UUID, person: Any, given: dict[str, Any], *, crew_id: UUID | None = None) -> e.Crew:
    """Put a member of the place on its crew. Someone who was on it before comes back, with what is given."""
    person = as_uuid(person)
    if not containers.is_member(person, place):
        raise Conflict(code="crew_not_a_member")
    s = store()
    found = s.crews.find(place, person)
    if found is not None:
        if found.active:
            raise Conflict(code="crew_already")
        _apply(found, {**{k: v for k, v in given.items() if v not in (None, "", [])}, "active": True})
        found.updated_at = now()
        s.crews.save(found)
        return found
    who = actors.actor(person)
    c = e.Crew(id=crew_id or new_id(), container_id=place, person=person, name="", created_at=now())
    _apply(c, {**given, "name": given.get("name") or (who.display_name if who else "")})
    c.updated_at = c.created_at
    s.crews.add(c)
    return c


def change(crew_id: Any, given: dict[str, Any], place: UUID | None = None) -> e.Crew:
    c = get(crew_id, place)
    _apply(c, given)
    c.updated_at = now()
    store().crews.save(c)
    return c


def of_place(place: UUID, skill: str = "", *, inactive: bool = True) -> list[e.Crew]:
    return store().crews.of(place, skill, inactive=inactive)


def of_person(person: UUID) -> list[e.Crew]:
    return store().crews.of_person(person)


# Shifts.

def find_shift(shift_id: Any, place: UUID) -> e.Shift:
    try:
        found = store().shifts.get(as_uuid(shift_id))
    except ValueError:
        found = None
    if found is None or found.container_id != place:
        raise NotFound(code="shift_not_found")
    return found


def add_shift(place: UUID, crew_id: Any, starts_at: datetime, ends_at: datetime, *, asset: Any = None,
              note: str = "") -> e.Shift:
    """A time a crew member works. Their shifts may not overlap."""
    c = get(crew_id, place)
    if not c.active:
        raise Conflict(code="crew_not_active")
    with refusals():
        rules.shift_times(starts_at, ends_at)
        note = rules.text(note, "note", 300)
    if any(x.cancelled_at is None for x in store().shifts.of_crew([c.id], starts_at, ends_at)):
        raise Conflict(code="shift_overlaps")
    shift = e.Shift(id=new_id(), container_id=place, crew_id=c.id, starts_at=starts_at, ends_at=ends_at,
                    asset_id=as_uuid(asset) if asset else None, note=note, created_at=now())
    store().shifts.add(shift)
    return shift


def cancel_shift(shift_id: Any, place: UUID) -> e.Shift:
    shift = find_shift(shift_id, place)
    if shift.cancelled_at is None:
        shift.cancelled_at = now()
        store().shifts.save(shift)
    return shift


def shifts(place: UUID, start: datetime, end: datetime, crew_ids: list[UUID] | None = None) -> list[e.Shift]:
    return store().shifts.between(place, start, end, crew_ids)


def mine(person: UUID, start: datetime, days: int = 14) -> list[tuple[e.Crew, e.Shift]]:
    crews = {c.id: c for c in of_person(person)}
    found = store().shifts.of_crew(list(crews), start, start + timedelta(days=days)) if crews else []
    return [(crews[x.crew_id], x) for x in found if x.cancelled_at is None]


def shifts_of(place: UUID, person: UUID, start: datetime, end: datetime) -> list[e.Shift]:
    """A person's shifts in a place between two moments, not cancelled."""
    ids = [c.id for c in store().crews.of_person(person) if c.container_id == place]
    return [x for x in store().shifts.of_crew(ids, start, end) if x.cancelled_at is None] if ids else []


def on_shift(crew_id: UUID, at: datetime) -> e.Shift | None:
    for x in store().shifts.of_crew([crew_id], at, at):
        if x.cancelled_at is None:
            return x
    return None
