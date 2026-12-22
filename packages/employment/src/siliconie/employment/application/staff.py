"""Staff records and employments: hiring, moving, suspending and ending, with the position's roles following."""
from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID

from siliconie.authority.interface import api as authority
from siliconie.container.interface import api as containers
from siliconie.identity.interface import api as identity
from siliconie.kernel import Context, new_id
from siliconie.positions.interface import api as positions

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Ended, Hired, Moved
from .ports import as_uuid, now, store, today

PRIVATE = ("birth_day", "national_id", "emergency_name", "emergency_phone")
HOLDING = (e.ACTIVE, e.SUSPENDED)


# -- records --------------------------------------------------------------------------------------------------------
def employee(ctx: Context, employee_id: Any) -> e.Employee:
    found = store().employees.get(as_uuid(employee_id, "employee") or new_id())
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_employee")
    return found


def employment(ctx: Context, employment_id: Any, *, lock: bool = False) -> e.Employment:
    key = as_uuid(employment_id, "employment") or new_id()
    found = store().employments.locked(key) if lock else store().employments.get(key)
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_employment")
    return found


def _details(x: e.Employee, given: dict[str, Any]) -> None:
    if "number" in given:
        x.number = rules.number(given["number"])
    if "work_email" in given:
        x.work_email = rules.email(given["work_email"])
    if "work_phone" in given:
        x.work_phone = rules.phone(given["work_phone"], "work_phone")
    if "birth_day" in given:
        x.birth_day = rules.day(given["birth_day"], "birth_day")
        if x.birth_day and x.birth_day >= today():
            raise Rejected("birth_day", "invalid_date")
    if "national_id" in given:
        x.national_id = rules.text(given["national_id"], "national_id", 40)
    if "emergency_name" in given:
        x.emergency_name = rules.text(given["emergency_name"], "emergency_name", 120)
    if "emergency_phone" in given:
        x.emergency_phone = rules.phone(given["emergency_phone"], "emergency_phone")
    if "note" in given:
        x.note = rules.long_text(given["note"], "note", 5000)


def update(ctx: Context, employee_id: Any, given: dict[str, Any]) -> e.Employee:
    x = employee(ctx, employee_id)
    _details(x, given)
    if "number" in given:
        _number_free(ctx, x.number, x.id)
    x.updated_at = now()
    store().employees.save(x)
    return x


def _number_free(ctx: Context, number: str, mine: UUID | None) -> None:
    found = store().employees.by_number(ctx.container.id, number)
    if found is not None and found.id != mine:
        raise Rejected("number", "staff_number_taken")


# -- the seat and its roles -----------------------------------------------------------------------------------------
def _seat(ctx: Context, position_id: Any, *, leaving: UUID | None = None) -> dict[str, Any]:
    p = positions.position(as_uuid(position_id, "position"))
    if p is None or p["container"] != ctx.container.id:
        raise Rejected("position", "no_such_position")
    if p["status"] != positions.OPEN:
        raise Refused("position_not_open")
    held = [x for x in store().employments.holding([p["id"]]) if x.id != leaving]
    if len(held) >= p["headcount"]:
        raise Refused("position_full")
    return p


def _manager(ctx: Context, value: Any, person: UUID) -> UUID | None:
    who = as_uuid(value, "manager")
    if who is None:
        return None
    if who == person:
        raise Rejected("manager", "manager_is_self")
    if not containers.is_member(who, ctx.container.id, through_ancestors=True):
        raise Rejected("manager", "manager_not_a_member")
    return who


def _boss_of(ctx: Context, position: dict[str, Any], person: UUID) -> UUID | None:
    """Whoever holds the position this one reports to, when there is just one."""
    if position["reports_to"] is None:
        return None
    held = [x for x in store().employments.holding([position["reports_to"]]) if x.status == e.ACTIVE]
    people = {store().employees.get(x.employee_id).person_id for x in held}
    return next(iter(people)) if len(people) == 1 and person not in people else None


def give_roles(ctx: Context, x: e.Employment, person: UUID, codes: list[str]) -> None:
    """Give the person the position's roles they do not hold here already, and keep which were given."""
    have = set(authority.roles_of(person, x.container_id)) | {g["role"] for g in x.granted}
    for code in codes:
        if code in have:
            continue
        given = authority.give_role(ctx, person, x.container_id, code, origin="employment",
                                    reason="Given by the position they hold")
        x.granted.append({"id": str(given), "role": code})
        have.add(code)


def take_roles(ctx: Context, x: e.Employment, keep: list[str] | None = None) -> None:
    """Take back the roles this employment gave, except those still in ``keep``."""
    left = []
    for g in x.granted:
        if keep is not None and g["role"] in keep:
            left.append(g)
        else:
            authority.end_role(ctx, UUID(g["id"]), reason="No longer given by their position")
    x.granted = left


def _event(ctx: Context, x: e.Employment, kind: str, on: date, before: dict[str, Any] | None = None,
           after: dict[str, Any] | None = None, note: Any = "") -> None:
    store().events.add(e.Event(id=new_id(), employment_id=x.id, kind=kind, on=on, before=before or {},
                               after=after or {}, note=rules.long_text(note, "note", 2000),
                               by=None if ctx.actor.system else ctx.actor.id, at=now()))


def _plain(values: dict[str, Any]) -> dict[str, Any]:
    return {k: (str(v) if isinstance(v, (UUID, date)) else v) for k, v in values.items()}


# -- hiring and after -----------------------------------------------------------------------------------------------
def hire(ctx: Context, given: dict[str, Any]) -> tuple[e.Employee, e.Employment]:
    """Take a person on in a position: their staff record (made, or opened again if they left), an employment, and
    the position's roles. They become a member of the place if they were not one."""
    person = as_uuid(given.get("person"), "person")
    if person is None:
        raise Rejected("person", "required")
    if not identity.actors([person]):
        raise Rejected("person", "no_such_person")
    p = _seat(ctx, given.get("position"))
    start = rules.day(given.get("start_on"), "start_on") or today()
    s = store()
    x = s.employees.of_person(ctx.container.id, person)
    if x is not None and any(m.status in HOLDING for m in s.employments.current(x.id)):
        raise Refused("already_employed")
    made = x is None
    if made:
        number = rules.number(given["number"]) if given.get("number") else None
        while number is None or s.employees.by_number(ctx.container.id, number):
            if number is not None and given.get("number"):
                raise Rejected("number", "staff_number_taken")
            prefix = str(ctx.settings("employment.number_prefix") or "")
            number = rules.next_number(prefix, s.employees.next_number(ctx.container.id))
        x = e.Employee(id=new_id(), container_id=ctx.container.id, person_id=person, number=number,
                       created_at=now())
    _details(x, {k: v for k, v in given.items() if k in (*PRIVATE, "work_email", "work_phone", "note")})
    x.status, x.updated_at = e.ACTIVE, now()
    containers.admit(ctx, ctx.container.id, person)
    (s.employees.add if made else s.employees.save)(x)
    m = e.Employment(id=new_id(), container_id=ctx.container.id, employee_id=x.id, position_id=p["id"],
                     manager_id=_manager(ctx, given["manager"], person) if given.get("manager")
                     else _boss_of(ctx, p, person),
                     type=rules.one_of(given.get("type") or "full_time", e.TYPES, "type", "invalid_employment_type"),
                     arrangement=rules.one_of(given.get("arrangement") or "onsite", e.ARRANGEMENTS, "arrangement",
                                              "invalid_arrangement"),
                     start_on=start, created_at=now(), updated_at=now())
    give_roles(ctx, m, person, p["roles"])
    s.employments.add(m)
    _event(ctx, m, e.HIRED, start, after=_plain({"position": p["id"], "type": m.type, "manager": m.manager_id}),
           note=given.get("note_on_hire", ""))
    ctx.emit(Hired(employee=x.id, employment=m.id, person=person, container=x.container_id, position=p["id"]))
    return x, m


def move(ctx: Context, employment_id: Any, given: dict[str, Any]) -> e.Employment:
    """Into another position here: a promotion, transfer or demotion. Its roles follow."""
    m = employment(ctx, employment_id, lock=True)
    if m.status != e.ACTIVE:
        raise Refused("employment_not_active")
    x = store().employees.get(m.employee_id)
    p = _seat(ctx, given.get("position"), leaving=m.id)
    if p["id"] == m.position_id:
        raise Rejected("position", "same_position")
    was = m.position_id
    take_roles(ctx, m, keep=p["roles"])
    m.position_id = p["id"]
    if "manager" in given:
        m.manager_id = _manager(ctx, given["manager"], x.person_id)
    else:
        m.manager_id = _boss_of(ctx, p, x.person_id) or m.manager_id
    give_roles(ctx, m, x.person_id, p["roles"])
    m.updated_at = now()
    store().employments.save(m)
    _event(ctx, m, e.MOVED, rules.day(given.get("on"), "on") or today(), before=_plain({"position": was}),
           after=_plain({"position": p["id"], "manager": m.manager_id}), note=given.get("note", ""))
    ctx.emit(Moved(employee=x.id, employment=m.id, person=x.person_id, container=m.container_id, position=p["id"],
                   was=was))
    return m


def change(ctx: Context, employment_id: Any, given: dict[str, Any]) -> e.Employment:
    """Its manager, type or arrangement."""
    m = employment(ctx, employment_id, lock=True)
    if m.status == e.ENDED:
        raise Refused("employment_ended")
    person = store().employees.get(m.employee_id).person_id
    before = {"manager": m.manager_id, "type": m.type, "arrangement": m.arrangement}
    if "manager" in given:
        m.manager_id = _manager(ctx, given["manager"], person)
    if "type" in given:
        m.type = rules.one_of(given["type"], e.TYPES, "type", "invalid_employment_type")
    if "arrangement" in given:
        m.arrangement = rules.one_of(given["arrangement"], e.ARRANGEMENTS, "arrangement", "invalid_arrangement")
    after = {"manager": m.manager_id, "type": m.type, "arrangement": m.arrangement}
    if after != before:
        m.updated_at = now()
        store().employments.save(m)
        changed = [k for k in after if after[k] != before[k]]
        _event(ctx, m, e.CHANGED, today(), before=_plain({k: before[k] for k in changed}),
               after=_plain({k: after[k] for k in changed}), note=given.get("note", ""))
    return m


def suspend(ctx: Context, employment_id: Any, note: Any) -> e.Employment:
    """Keep the seat but take its roles back, as during an investigation."""
    m = employment(ctx, employment_id, lock=True)
    if m.status != e.ACTIVE:
        raise Refused("employment_not_active")
    take_roles(ctx, m)
    m.status, m.updated_at = e.SUSPENDED, now()
    store().employments.save(m)
    _event(ctx, m, e.SUSPENDED_EV, today(), note=rules.text(note, "note", 2000, needed=True))
    return m


def reactivate(ctx: Context, employment_id: Any, note: Any) -> e.Employment:
    m = employment(ctx, employment_id, lock=True)
    if m.status != e.SUSPENDED:
        raise Refused("employment_not_suspended")
    p = positions.position(m.position_id)
    give_roles(ctx, m, store().employees.get(m.employee_id).person_id, p["roles"] if p else [])
    m.status, m.updated_at = e.ACTIVE, now()
    store().employments.save(m)
    _event(ctx, m, e.REACTIVATED, today(), note=note)
    return m


def end(ctx: Context, employment_id: Any, given: dict[str, Any]) -> e.Employment:
    """It ends: why and on which day. Its roles are taken back and its active contracts end; with no other
    employment here, the person has left."""
    m = employment(ctx, employment_id, lock=True)
    if m.status == e.ENDED:
        raise Refused("employment_ended")
    reason = rules.one_of(given.get("reason") or "", e.END_REASONS, "reason", "invalid_end_reason")
    on = rules.day(given.get("end_on"), "end_on") or today()
    rules.window(m.start_on, on)
    take_roles(ctx, m)
    m.status, m.end_on, m.end_reason, m.updated_at = e.ENDED, on, reason, now()
    store().employments.save(m)
    for c in store().contracts.of([m.id]):
        if c.status in (e.ACTIVE, e.DRAFT):
            c.status = e.ENDED if c.status == e.ACTIVE else e.CANCELLED
            c.end_on = c.end_on if c.end_on and c.end_on <= on else on
            c.updated_at = now()
            store().contracts.save(c)
    _event(ctx, m, e.ENDED_EV, on, after={"reason": reason}, note=given.get("note", ""))
    x = store().employees.locked(m.employee_id)
    left = not any(o.status in HOLDING for o in store().employments.current(x.id))
    if left:
        x.status, x.updated_at = e.LEFT, now()
        store().employees.save(x)
    ctx.emit(Ended(employee=x.id, employment=m.id, person=x.person_id, container=m.container_id, reason=reason,
                   left=left))
    return m


def sync(ctx: Context, position_id: Any) -> int:
    """Give a position's holders the roles it grants now that they lack (by the caller, as if by hand)."""
    p = positions.position(as_uuid(position_id, "position"))
    if p is None or p["container"] != ctx.container.id:
        raise Refused("no_such_position")
    given = 0
    for m in store().employments.holding([p["id"]]):
        if m.status != e.ACTIVE:
            continue
        m = store().employments.locked(m.id)
        before = len(m.granted)
        give_roles(ctx, m, store().employees.get(m.employee_id).person_id, p["roles"])
        if len(m.granted) != before:
            m.updated_at = now()
            store().employments.save(m)
            given += len(m.granted) - before
    return given


def follow_position(ctx: Context, position_id: UUID, roles: list[str]) -> int:
    """A position's roles changed: take back from its holders those it no longer grants. New ones wait for
    ``sync`` by someone who may give them."""
    taken = 0
    for m in store().employments.holding([position_id]):
        m = store().employments.locked(m.id)
        before = len(m.granted)
        take_roles(ctx, m, keep=roles)
        if len(m.granted) != before:
            m.updated_at = now()
            store().employments.save(m)
            taken += before - len(m.granted)
    return taken
