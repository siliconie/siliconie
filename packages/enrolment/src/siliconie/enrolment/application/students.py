"""Students and their guardians."""
from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import StudentAdded
from .ports import as_uuid, now, store

MOST_GUARDIANS = 6


def student(ctx: Context, key: UUID) -> e.Student:
    found = store().students.get(key)
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_student")
    return found


def _details(s: e.Student, given: dict[str, Any]) -> None:
    if "name" in given:
        s.name = rules.text(given["name"], "name", 120, needed=True)
    if "date_of_birth" in given:
        born = given["date_of_birth"] if isinstance(given["date_of_birth"], date) else None
        if born and born > date.today():
            raise Rejected("date_of_birth", "student_born_in_future")
        s.date_of_birth = born
    if "sex" in given:
        if given["sex"] not in e.SEXES:
            raise Rejected("sex", "invalid_student_sex")
        s.sex = given["sex"]
    if "email" in given:
        s.email = rules.email(given["email"], "email")
    if "phone" in given:
        s.phone = rules.phone(given["phone"], "phone")
    if "notes" in given:
        s.notes = rules.text(given["notes"], "notes", 4000)
    if "person" in given:
        s.person_id = as_uuid(given["person"], "person")


def next_number(place: UUID) -> str:
    n = store().students.counted(place) + 1
    while store().students.by_number(place, f"S{n:05d}"):
        n += 1
    return f"S{n:05d}"


def create(ctx: Context, given: dict[str, Any], *, application: UUID | None = None) -> e.Student:
    number = rules.number(given["number"]) if given.get("number") else next_number(ctx.container.id)
    if store().students.by_number(ctx.container.id, number):
        raise Rejected("number", "student_number_taken")
    s = e.Student(id=new_id(), container_id=ctx.container.id, number=number, name="", application_id=application,
                  joined_on=given.get("joined_on") or date.today(), created_at=now())
    _details(s, {"name": "", **given})
    store().students.add(s)
    ctx.emit(StudentAdded(student=s.id, container=s.container_id))
    return s


def change(ctx: Context, key: UUID, given: dict[str, Any]) -> e.Student:
    s = student(ctx, key)
    if "number" in given:
        number = rules.number(given["number"])
        other = store().students.by_number(ctx.container.id, number)
        if other and other.id != s.id:
            raise Rejected("number", "student_number_taken")
        s.number = number
    _details(s, given)
    store().students.save(s)
    return s


def _guardian(ctx: Context, g: e.Guardian, given: dict[str, Any]) -> None:
    if "name" in given:
        g.name = rules.text(given["name"], "name", 120, needed=True)
    if "relation" in given:
        g.relation = rules.text(given["relation"], "relation", 40)
    if "phone" in given:
        g.phone = rules.phone(given["phone"], "phone")
    if "email" in given:
        g.email = rules.email(given["email"], "email")
    if "person" in given:
        g.person_id = as_uuid(given["person"], "person")
    if "primary" in given:
        g.primary = bool(given["primary"])
    if not (g.phone or g.email or g.person_id):
        raise Rejected("phone", "guardian_needs_a_way_to_reach")


def add_guardian(ctx: Context, key: UUID, given: dict[str, Any]) -> e.Guardian:
    s = student(ctx, key)
    others = store().guardians.of(s.id)
    if len(others) >= MOST_GUARDIANS:
        raise Refused("too_many_guardians")
    g = e.Guardian(id=new_id(), student_id=s.id, name="", position=len(others))
    _guardian(ctx, g, {"name": "", "primary": not others, **given})
    _one_primary(g, others)
    store().guardians.add(g)
    return g


def change_guardian(ctx: Context, key: UUID, given: dict[str, Any]) -> e.Guardian:
    g = _own_guardian(ctx, key)
    _guardian(ctx, g, given)
    _one_primary(g, [x for x in store().guardians.of(g.student_id) if x.id != g.id])
    store().guardians.save(g)
    return g


def remove_guardian(ctx: Context, key: UUID) -> None:
    g = _own_guardian(ctx, key)
    store().guardians.remove(g.id)


def _own_guardian(ctx: Context, key: UUID) -> e.Guardian:
    g = store().guardians.get(key)
    if g is None:
        raise Refused("no_such_guardian")
    student(ctx, g.student_id)
    return g


def _one_primary(g: e.Guardian, others: list[e.Guardian]) -> None:
    if g.primary:
        for o in others:
            if o.primary:
                o.primary = False
                store().guardians.save(o)


def mine(person: UUID, place: UUID) -> list[tuple[e.Student, str]]:
    """The students someone may see here: themselves, and those they are a guardian of."""
    out: dict[UUID, tuple[e.Student, str]] = {s.id: (s, "self") for s in store().students.of_person(person, place)}
    for g in store().guardians.of_person(person):
        s = store().students.get(g.student_id)
        if s is not None and s.container_id == place and s.id not in out:
            out[s.id] = (s, g.relation or "guardian")
    return list(out.values())
