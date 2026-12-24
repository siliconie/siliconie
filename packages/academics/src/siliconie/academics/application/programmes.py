"""Programmes, subjects, and the curriculum that ties them: which subjects each stage of a programme takes."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .ports import as_uuid, now, store, used

MOST_IN_A_STAGE = 40


def programme(ctx: Context, key: UUID) -> e.Programme:
    found = store().programmes.get(key)
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_programme")
    return found


def subject(ctx: Context, key: UUID, field: str = "subject") -> e.Subject:
    found = store().subjects.get(key)
    if found is None or found.container_id != ctx.container.id:
        raise Rejected(field, "no_such_academic_subject")
    return found


def _programme_details(p: e.Programme, given: dict[str, Any]) -> None:
    if "name" in given:
        p.name = rules.text(given["name"], "name", 120, needed=True)
    if "description" in given:
        p.description = rules.text(given["description"], "description", 2000)
    if "level" in given:
        p.level = rules.text(given["level"], "level", 40)
    if "stage_label" in given:
        p.stage_label = rules.text(given["stage_label"], "stage_label", 20)
    if "stages" in given:
        stages = rules.whole(given["stages"], "stages", 1, 20)
        if stages < p.stages and (any(x.stage > stages for x in store().entries.of(p.id)) or any(
                c.stage > stages for c in store().classes.of(p.container_id, programme=p.id))):
            raise Rejected("stages", "stages_in_use")
        p.stages = stages
    if "active" in given:
        p.active = bool(given["active"])


def create_programme(ctx: Context, given: dict[str, Any]) -> e.Programme:
    code = rules.code(given.get("code"))
    if store().programmes.by_code(ctx.container.id, code):
        raise Rejected("code", "academic_code_taken")
    p = e.Programme(id=new_id(), container_id=ctx.container.id, code=code, name="", created_at=now())
    _programme_details(p, {"name": "", **given})
    store().programmes.add(p)
    return p


def change_programme(ctx: Context, key: UUID, given: dict[str, Any]) -> e.Programme:
    p = programme(ctx, key)
    if "code" in given:
        code = rules.code(given["code"])
        other = store().programmes.by_code(ctx.container.id, code)
        if other and other.id != p.id:
            raise Rejected("code", "academic_code_taken")
        p.code = code
    _programme_details(p, given)
    store().programmes.save(p)
    return p


def remove_programme(ctx: Context, key: UUID) -> None:
    p = programme(ctx, key)
    if store().classes.counted(programme=p.id):
        raise Refused("programme_in_use")
    for x in store().entries.of(p.id):
        store().entries.remove(x.id)
    store().programmes.remove(p.id)


def create_subject(ctx: Context, given: dict[str, Any]) -> e.Subject:
    code = rules.code(given.get("code"))
    if store().subjects.by_code(ctx.container.id, code):
        raise Rejected("code", "academic_code_taken")
    s = e.Subject(id=new_id(), container_id=ctx.container.id, code=code,
                  name=rules.text(given.get("name"), "name", 120, needed=True),
                  description=rules.text(given.get("description"), "description", 2000), created_at=now())
    store().subjects.add(s)
    return s


def change_subject(ctx: Context, key: UUID, given: dict[str, Any]) -> e.Subject:
    s = store().subjects.get(key)
    if s is None or s.container_id != ctx.container.id:
        raise Refused("no_such_academic_subject")
    if "code" in given:
        code = rules.code(given["code"])
        other = store().subjects.by_code(ctx.container.id, code)
        if other and other.id != s.id:
            raise Rejected("code", "academic_code_taken")
        s.code = code
    if "name" in given:
        s.name = rules.text(given["name"], "name", 120, needed=True)
    if "description" in given:
        s.description = rules.text(given["description"], "description", 2000)
    if "active" in given:
        s.active = bool(given["active"])
    store().subjects.save(s)
    return s


def remove_subject(ctx: Context, key: UUID) -> None:
    """Only a subject nothing uses goes; one in a curriculum or a class is made inactive instead."""
    s = store().subjects.get(key)
    if s is None or s.container_id != ctx.container.id:
        raise Refused("no_such_academic_subject")
    if store().entries.using(s.id) or store().teachings.using(s.id) or used("subject", s.id):
        raise Refused("subject_in_use")
    store().subjects.remove(s.id)


def set_entry(ctx: Context, programme_id: UUID, given: dict[str, Any]) -> e.Entry:
    """Put a subject in a stage of a programme, or change how it is taken there."""
    p = programme(ctx, programme_id)
    stage = rules.whole(given.get("stage"), "stage", 1, p.stages)
    s = subject(ctx, as_uuid(given.get("subject"), "subject") or _missing("subject"))
    if not s.active:
        raise Rejected("subject", "subject_inactive")
    prerequisites = []
    for raw in given.get("prerequisites") or []:
        other = subject(ctx, as_uuid(raw, "prerequisites") or _missing("prerequisites"), "prerequisites")
        if other.id == s.id:
            raise Rejected("prerequisites", "own_prerequisite")
        if str(other.id) not in prerequisites:
            prerequisites.append(str(other.id))
    x = store().entries.find(p.id, stage, s.id)
    if x is None:
        if len(store().entries.of(p.id, stage)) >= MOST_IN_A_STAGE:
            raise Refused("too_many_subjects")
        x = e.Entry(id=new_id(), programme_id=p.id, subject_id=s.id, stage=stage,
                    position=len(store().entries.of(p.id, stage)))
        x.required, x.credits, x.prerequisites = bool(given.get("required", True)), rules.amount(
            given.get("credits"), "credits", 1000), prerequisites
        store().entries.add(x)
        return x
    if "required" in given:
        x.required = bool(given["required"])
    if "credits" in given:
        x.credits = rules.amount(given["credits"], "credits", 1000)
    if "prerequisites" in given:
        x.prerequisites = prerequisites
    store().entries.save(x)
    return x


def remove_entry(ctx: Context, key: UUID) -> None:
    x = store().entries.get(key)
    if x is None or store().programmes.get(x.programme_id) is None or \
            store().programmes.get(x.programme_id).container_id != ctx.container.id:
        raise Refused("no_such_curriculum_entry")
    store().entries.remove(x.id)


def _missing(field: str) -> UUID:
    raise Rejected(field, "required")
