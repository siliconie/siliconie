"""Registering patients, finding them, and their clinical record. Every look at or change to a record is logged with
who did it; the patient sees that log too."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Linked, Registered
from .ports import as_uuid, now, store, today

DETAILS = ("name", "sex", "date_of_birth", "phone", "email", "address", "national_id", "next_of_kin")
CLINICAL = ("blood_group", "allergies", "conditions", "notes")


def log(ctx: Context, p: e.Patient, what: str, note: str = "") -> None:
    store().accesses.add(e.Access(id=new_id(), container_id=p.container_id, patient_id=p.id,
                                  by=ctx.actor.id if ctx.actor else None, what=what, at=now(), note=note[:200]))


def get(ctx: Context, key: Any, *, lock: bool = False) -> e.Patient:
    pid = as_uuid(key, "id")
    p = (store().patients.locked(pid) if lock else store().patients.get(pid)) if pid else None
    if p is None or p.container_id != ctx.container.id:
        raise Refused("no_such_patient")
    return p


def _details(p: e.Patient, given: dict[str, Any]) -> None:
    if "name" in given:
        p.name = rules.text(given["name"], "name", 160, needed=True)
    if "sex" in given:
        p.sex = rules.sex(given["sex"])
    if "date_of_birth" in given:
        p.date_of_birth = rules.birth(given["date_of_birth"], today())
    if "phone" in given:
        p.phone = rules.phone(given["phone"])
    if "email" in given:
        p.email = rules.email(given["email"])
    if "address" in given:
        p.address = rules.text(given["address"], "address", 300)
    if "national_id" in given:
        p.national_id = rules.text(given["national_id"], "national_id", 40)
    if "next_of_kin" in given:
        p.next_of_kin = rules.kin(given["next_of_kin"])


def register(ctx: Context, given: dict[str, Any]) -> e.Patient:
    number = rules.number(given.get("number"))
    place = ctx.container.id
    if number and store().patients.by_number(place, number) is not None:
        raise Refused("patient_number_taken")
    p = e.Patient(id=new_id(), container_id=place, number=number or "", name="", created_by=ctx.actor.id,
                  created_at=now())
    _details(p, {"name": given.get("name"), **{k: given[k] for k in DETAILS if k in given and k != "name"}})
    if not p.number:
        p.number = f"P-{store().patients.next_number(place):06d}"
    store().patients.add(p)
    log(ctx, p, e.REGISTERED)
    ctx.emit(Registered(patient=p.id, container=place))
    ctx.changed("patients.patient", resource=p.id)
    return p


def change(ctx: Context, key: Any, given: dict[str, Any]) -> e.Patient:
    p = get(ctx, key, lock=True)
    if not p.active:
        raise Refused("patient_archived")
    _details(p, {k: v for k, v in given.items() if k in DETAILS})
    p.changed_at = now()
    store().patients.save(p)
    log(ctx, p, e.CHANGED, "details")
    ctx.changed("patients.patient", resource=p.id)
    return p


def find(ctx: Context, words: str, *, archived: bool = False) -> list[e.Patient]:
    words = rules.text(words, "q", 100)
    return store().patients.find(ctx.container.id, words, active=None if archived else True)


def open_record(ctx: Context, key: Any) -> e.Patient:
    """The whole record, for clinical staff: the look is logged."""
    p = get(ctx, key)
    log(ctx, p, e.VIEWED)
    return p


def set_clinical(ctx: Context, key: Any, given: dict[str, Any]) -> e.Patient:
    p = get(ctx, key, lock=True)
    if not p.active:
        raise Refused("patient_archived")
    changed = []
    if "blood_group" in given:
        p.blood_group = rules.blood_group(given["blood_group"])
        changed.append("blood group")
    if "allergies" in given:
        p.allergies = rules.allergies(given["allergies"])
        changed.append("allergies")
    if "conditions" in given:
        p.conditions = rules.conditions(given["conditions"])
        changed.append("conditions")
    if "notes" in given:
        p.notes = rules.text(given["notes"], "notes", 10_000)
        changed.append("notes")
    if not changed:
        raise Rejected("allergies", "nothing_to_change")
    p.changed_at = now()
    store().patients.save(p)
    log(ctx, p, e.CHANGED, ", ".join(changed))
    ctx.changed("patients.patient", resource=p.id)
    return p


def link(ctx: Context, key: Any, person: Any) -> e.Patient:
    """Link the record to the patient's own account (or unlink it with none), so they can see it."""
    p = get(ctx, key, lock=True)
    who = as_uuid(person, "person")
    if who is not None and any(x.container_id == p.container_id and x.id != p.id
                               for x in store().patients.of_person(who)):
        raise Refused("person_already_a_patient")
    p.person_id = who
    store().patients.save(p)
    log(ctx, p, e.LINKED, "linked" if who else "unlinked")
    if who is not None:
        ctx.emit(Linked(patient=p.id, container=p.container_id, person=who))
    ctx.changed("patients.patient", resource=p.id)
    return p


def archive(ctx: Context, key: Any, undo: bool = False) -> e.Patient:
    p = get(ctx, key, lock=True)
    p.active = undo
    store().patients.save(p)
    log(ctx, p, e.ARCHIVED, "restored" if undo else "archived")
    ctx.changed("patients.patient", resource=p.id)
    return p


def accesses(ctx: Context, key: Any) -> list[e.Access]:
    return store().accesses.of(get(ctx, key).id)


def mine(ctx: Context) -> list[e.Patient]:
    """The records of the person asking, at this place."""
    return [p for p in store().patients.of_person(ctx.actor.id) if p.container_id == ctx.container.id]


def my_record(ctx: Context, key: Any) -> e.Patient:
    p = store().patients.get(as_uuid(key, "id"))
    if p is None or p.person_id != ctx.actor.id or p.container_id != ctx.container.id:
        raise Refused("no_such_patient")
    return p


def of_person(place: UUID, person: UUID) -> list[e.Patient]:
    return [p for p in store().patients.of_person(person) if p.container_id == place]


def patient_for(place: UUID, key: UUID) -> e.Patient | None:
    p = store().patients.get(key)
    return p if p is not None and p.container_id == place else None
