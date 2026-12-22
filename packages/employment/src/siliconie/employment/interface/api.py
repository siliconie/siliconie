"""For other packages, such as leave, attendance and payroll: who works where, in which position, managed by whom.

    from siliconie.employment.interface import api as employment

    employment.of_person(place, person)   # {"employee", "number", "status", "employments": [...]} or None
    employment.manager_of(place, person)  # the person's manager here, or None
    employment.staff(place)               # every active employee's person id
    employment.team_of(place, manager)    # the people a manager manages
    employment.hire(ctx, person, position, start_on)  # take someone on, as employment.hire does
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from ..application import staff as hiring
from ..application.ports import refusals, store
from ..domain import entities as e


def of_person(place: UUID, person: UUID) -> dict[str, Any] | None:
    x = store().employees.of_person(place, person)
    if x is None:
        return None
    return {"employee": x.id, "person": x.person_id, "number": x.number, "status": x.status,
            "employments": [{"id": m.id, "position": m.position_id, "manager": m.manager_id, "type": m.type,
                             "status": m.status, "start_on": m.start_on, "end_on": m.end_on}
                            for m in store().employments.of(x.id)]}


def employed(place: UUID, person: UUID) -> bool:
    found = of_person(place, person)
    return found is not None and any(m["status"] == e.ACTIVE for m in found["employments"])


def manager_of(place: UUID, person: UUID) -> UUID | None:
    found = of_person(place, person)
    for m in (found or {}).get("employments", []):
        if m["status"] == e.ACTIVE and m["manager"] is not None:
            return m["manager"]
    return None


def staff(place: UUID) -> list[UUID]:
    found = store().employments.in_place(place, statuses=[e.ACTIVE])
    people = {x.id: x.person_id for x in store().employees.many({m.employee_id for m in found})}
    return list(dict.fromkeys(people[m.employee_id] for m in found))


def team_of(place: UUID, manager: UUID) -> list[UUID]:
    """The people this person manages here."""
    found = store().employments.managed_by(place, manager)
    people = {x.id: x.person_id for x in store().employees.many({m.employee_id for m in found})}
    return list(dict.fromkeys(people[m.employee_id] for m in found))


def hire(ctx: Context, person: UUID, position: UUID, start_on: Any = None) -> UUID:
    """Take a person on in a position, as ``employment.hire`` does: check first that the caller may hire. The new
    employment's id; errors are the kernel's."""
    with refusals():
        return hiring.hire(ctx, {"person": person, "position": position, "start_on": start_on})[1].id
