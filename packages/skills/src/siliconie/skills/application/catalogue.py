"""A place's skills, who holds them, and what targets need."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .ports import as_uuid, now, store, target_of


# -- the catalogue --------------------------------------------------------------------------------------------------
def skill(ctx: Context, skill_id: Any, *, usable: bool = False) -> e.Skill:
    found = store().skills.get(as_uuid(skill_id, "skill") or new_id())
    if found is None or found.container_id != ctx.container.id:
        raise Rejected("skill", "no_such_skill")
    if usable and found.archived:
        raise Rejected("skill", "skill_archived")
    return found


def create(ctx: Context, given: dict[str, Any]) -> e.Skill:
    name = rules.text(given.get("name"), "name", 80, needed=True)
    if store().skills.named(ctx.container.id, name):
        raise Rejected("name", "skill_exists")
    x = e.Skill(id=new_id(), container_id=ctx.container.id, name=name,
                category=rules.text(given.get("category"), "category", 60).lower(),
                description=rules.text(given.get("description"), "description", 1000), created_at=now())
    store().skills.add(x)
    return x


def change(ctx: Context, skill_id: Any, given: dict[str, Any]) -> e.Skill:
    x = skill(ctx, skill_id)
    if "name" in given:
        name = rules.text(given["name"], "name", 80, needed=True)
        other = store().skills.named(ctx.container.id, name)
        if other is not None and other.id != x.id:
            raise Rejected("name", "skill_exists")
        x.name = name
    if "category" in given:
        x.category = rules.text(given["category"], "category", 60).lower()
    if "description" in given:
        x.description = rules.text(given["description"], "description", 1000)
    if "archived" in given:
        x.archived = bool(given["archived"])
    store().skills.save(x)
    return x


# -- who holds what -------------------------------------------------------------------------------------------------
def _member(ctx: Context, person: Any) -> UUID:
    who = as_uuid(person, "person")
    if who is None or not containers.is_member(who, ctx.container.id, through_ancestors=True):
        raise Rejected("person", "holder_not_a_member")
    return who


def hold(ctx: Context, person: Any, given: dict[str, Any], *, verify: bool) -> e.Held:
    """Say a person holds a skill at a level. Staff (``verify``) confirm it as they say it; a person saying it of
    themselves takes back an earlier confirmation when the level changes."""
    who = _member(ctx, person)
    s = skill(ctx, given.get("skill"), usable=True)
    lvl = rules.level(given.get("level"))
    found = store().holdings.find(ctx.container.id, who, s.id)
    if found is None:
        found = e.Held(id=new_id(), container_id=ctx.container.id, person_id=who, skill_id=s.id, level=lvl)
        made = True
    else:
        made = False
        if found.level != lvl and not verify:
            found.verified_by = found.verified_at = None
        found.level = lvl
    if "since" in given:
        found.since = rules.day(given["since"], "since")
    if "evidence" in given:
        found.evidence = rules.text(given["evidence"], "evidence", 1000)
    if verify:
        found.verified_by, found.verified_at = (None if ctx.actor.system else ctx.actor.id), now()
    found.updated_at = now()
    (store().holdings.add if made else store().holdings.save)(found)
    return found


def drop(ctx: Context, held_id: Any, *, own: bool) -> None:
    found = store().holdings.get(as_uuid(held_id, "id") or new_id())
    if found is None or found.container_id != ctx.container.id or own and found.person_id != ctx.actor.id:
        raise Refused("no_such_holding")
    store().holdings.remove(found.id)


# -- what targets need ----------------------------------------------------------------------------------------------
def target(ctx: Context, target_type: Any, target_id: Any) -> tuple[str, str, str]:
    """The target's type, id and title, once its package says it is kept here."""
    kind = rules.text(target_type, "target_type", 40, needed=True)
    key = rules.text(target_id, "target_id", 64, needed=True)
    plugged = target_of(kind)
    if plugged.place(ctx, key) != ctx.container.id:
        raise Rejected("target_id", "no_such_target")
    return kind, key, plugged.title(ctx, key)


def need(ctx: Context, target_type: Any, target_id: Any, given: dict[str, Any]) -> e.Need:
    """A target needs a skill at least at a level. Said again, the level and whether it is required change."""
    kind, key, _ = target(ctx, target_type, target_id)
    s = skill(ctx, given.get("skill"), usable=True)
    lvl = rules.level(given.get("level", 1))
    found = store().needs.find(kind, key, s.id)
    if found is None:
        found = e.Need(id=new_id(), container_id=ctx.container.id, target_type=kind, target_id=key, skill_id=s.id,
                       level=lvl, required=bool(given.get("required", True)))
        store().needs.add(found)
    else:
        found.level, found.required = lvl, bool(given.get("required", found.required))
        store().needs.save(found)
    return found


def unneed(ctx: Context, need_id: Any) -> None:
    found = store().needs.get(as_uuid(need_id, "id") or new_id())
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_need")
    store().needs.remove(found.id)


def levels_of(place: UUID, person: UUID) -> dict[UUID, int]:
    return {h.skill_id: h.level for h in store().holdings.of_person(place, person)}
